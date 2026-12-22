import AutoRPE.UtilsRPE.Classes.Procedure as Procedure
import AutoRPE.UtilsRPE.Classes.Subprogram as Subprogram
import AutoRPE.UtilsRPE.Classes.Interface as Interface
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.Getter as Getter
import warnings
import re

from os.path import join, isfile


def insert_use_rp_emulator_in_function(func_name: str, module: 'Module'):
    """
    Inserts a 'USE rp_emulator' statement after the function declaration in the module.

    Parameters:
        func_name (str): The name of the function to search for.
        module (Module): The module to modify.
    """
    for idx, line in enumerate(module.lines):
        if re.search(RegexPattern.subprogram_name_declaration % func_name, line, flags=re.IGNORECASE):
            module.lines.insert(idx + 1, "USE rp_emulator")
            return

def _find_statement_line(subrogram_lines: list, statement: str, min_index: int =0, max_index: int=-1):
    """
    Finds the index of the line of a module, subroutine... that contains a specific statement. Optionally,
    minimum and maximum indexes can be provided so only lines in that range are checked.

    Parameters:
        subrogram_lines (list[str]): Source code lines to search.
        statement (str): Case-insensitive regular expression to match.
        min_index (int, optional): Starting index (inclusive). Defaults to 0.
        max_index (int, optional): Ending index (exclusive). Defaults to -1
            (end of the list).

    Returns:
        int or None: Index of the matching line, or None if not found.
    """
    # Check that index values are correct:
    if min_index < 0: min_index = 0
    if max_index == -1 or max_index > len(subrogram_lines): max_index = len(subrogram_lines)

    for index, line in enumerate(subrogram_lines[min_index:max_index], start=min_index):
        if re.search(statement, line, re.I):
            return index


def insert_use_statement(vault: 'Vault', black_list: list[str]=[]):
    """
    Insert USE statements required for RPE support in modules, standalone
    subprograms and interfaces. Include additional precision modules
    when required.

    Parameters:
        vault (Vault): Vault containing the modules and interfaces to modify.
        black_list (list[str], optional): File paths or names to exclude
            when modifying explicit interface blocks.
    """
    # Adding module rp_emulator (in theory adding this to par_kind.f90 should be enough,
    # but theory fails and compiler complains so I'll add it everywhere
    for module in vault.modules.values():
        # Avoid editing files in the blacklist:
        if not module.rpe_file:
            continue
        # If an additional precision module is needed, add it here
        if module.is_module and module.additional_precision_module:
            module.lines.insert(1, f"\nUSE rp_emulator\nUSE read_precisions\n\nUSE {module.additional_precision_module}")
        # If no additional precision module is needed, and the file contains a module (not standalone subroutines/functions..)
        elif module.is_module:
            module.lines.insert(1, "\nUSE rp_emulator\nUSE read_precisions\n")
        else: # this means the file is a collection of subroutines/functions (not module.is_module)
            min_line = 0
            for subprogram in sorted(module.subprogram, key=lambda s: s.start_end[0]):
                # We need to add the modules if:
                # 1.- Subroutine is in an explicit interface block (these are handled below)
                # 2.- Subroutine is outside of a module (in a file that is a collection of subroutines)
                # Not if:
                # 1.- Subroutine is defined inside another subroutine (we use scope for that) with no interface
                if subprogram.scope in module.subprogram and not module.module_name.lower() == subprogram.name.lower():
                    continue
                insertion_line = _find_statement_line(module.lines, rf"\s*subroutine\s+{subprogram.name}\s*",
                                                      min_index=min_line) + 1
                module.lines.insert(insertion_line, "\nUSE rp_emulator\nUSE read_precisions\n")
                min_line = insertion_line
        module.update_module_lines()

    # Add USE rp_emulator to the abstract interfaces with rpe_var
    for interface in vault.interfaces_dictionary.values():
        if interface.is_abstract:  #TODO: find a way to handle explicit interface blocks at the same time as these ones
            # Check the different subprograms and variables
            for subprogram in interface.subprogram:
                for v in subprogram.variables:
                    if v.type == 'rpe_var':
                        # Add the statement
                        insert_use_rp_emulator_in_function(subprogram.name, interface.module)
                        interface.module.update_module_lines()
                        break
    # This second loop over the modules is to also take into account the explicit interface blocks.
    # TODO: In the future, we should read these in the `find_interfaces` function, like it is done
    # for the abstract ones. For now, we do this by checking if interface_block = True
    for module in vault.modules.values():
        if not module.rpe_file:
            continue
        if module.path in black_list or module.filename in black_list:
            continue
        for subprogram in module.subprogram:
            if not isinstance(subprogram, Interface.Interface) and subprogram.interface_block and any(var.type == "rpe_var" for var in subprogram.variables):
                insertion_line = _find_statement_line(module.lines, rf"\s*subroutine\s+{subprogram.name}\s*",
                                                      min_index=min_line) + 1
                # Only import rp_emulator - no need to import read_precisions:
                # we are not reading anything since it's an interface
                module.lines.insert(insertion_line, "\nUSE rp_emulator\n")


def create_read_precisions_module(path_to_sources: str, vault: 'Vault'):
    """
    Generates a Fortran module to read precision namelist and writes it to a file.

    Parameters:
        path_to_sources (str): The directory path where the module should be saved.
        vault (Vault): The vault containing the variables to be processed.
    """
    from os.path import dirname, abspath
    print("\n\nCreating module to read precision namelist...")

    # Get the number of rpe variables
    rpe_vars = [var for var in vault.variables if var.id is not None]
    rpe_vars.sort(key=lambda x: x.id)
    rpe_vars_number = len(rpe_vars)
    # Store information to be printed in used variables
    variables_info = ["\tvariable_info( % i) = \"!\t%s\t%s\t%s\"" %
                      (v.id, v.name, v.procedure.name, v.module.name) for v in rpe_vars]

    # Path to template is hardcoded
    package_directory = dirname(abspath(__file__))
    filename = package_directory + "/../AdditionalFiles/read_precisions_template"

    with open(filename, "r") as input_file:
        template = input_file.read()
    module = template.replace("%NUMBER_OF_RPE_VARS%", str(rpe_vars_number))
    module = module.replace("%VARIABLES_INFO%", "\n".join(variables_info))
    with open(join(path_to_sources, "read_precisions.f90"), "w") as output_file:
        output_file.write(module)


def add_sbits_to_rpe_variables(vault: 'Vault', main_module: str):
    """
    Assigns significant bits to RPE variables, truncating them based on their attributes.

    Parameters:
        vault (Vault): The vault containing the variables to be processed and truncated.
        main_module (str): name of the main module where rpe libraries will be imported.
    """
    print("\n\nAssigning significant bits...")

    def condition(v):
        return v.type == "rpe_var" and not v.is_parameter

    # List rpe variables
    rpe_variables = [var for var in vault.variables if condition(var)]
    # Split between allocatable and non allocatable, since they have to be truncate in different places
    allocatable, non_allocatable = split_vars_by_allocatable(rpe_variables)

    # # List types with allocatable members
    # type_with_allocatable_member = list(set([a.is_member_of.lower() for a in allocatable if a.is_member_of]))
    #
    # # List variables with allocatable members
    # var_with_rpe_allocatable_member = [var for var in vault.variables if
    #                                    var.type.lower() in type_with_allocatable_member]
    # Remove allocatable members from the list of allocatable
    allocatable = [a for a in allocatable if not a.is_member_of]

    # List non allocatable that appear in a namelist
    na_in_namelist, na_not_in_namelist = split_by_appearance_in_namelist(non_allocatable)
    # Truncate variables with allocatable rpe members
    # for variable in var_with_rpe_allocatable_member:
    #     insert_variable_precision_specification_to_allocatable_member(variable, var_counter, vault)

    # List var not declared as global, and divide between simple var and derived type with rpe member
    not_main_rpe_member, not_main, main = split_vars_by_main(na_not_in_namelist, vault)

    # List of all rpe var
    var_to_truncate = allocatable + na_in_namelist + not_main + main

    # Sort the list alphabetically so that namelist ordering won't depend on the platform
    var_to_truncate.sort(key=lambda x: x.name + x.procedure.name + x.module.name)

    # Assign a progressive id
    for index_var, var in enumerate(var_to_truncate):
        var.id = index_var
    # Now that id have been assigned, fill dictionary ids
    vault.index_variables()
    # Insert truncation statement

    # Truncate allocatable
    for variable in allocatable:
        # We only need to truncate if the variable is NOT in an explicit interface block!
        # Because we cannot have executable statements in explicit interface blocks
        if variable.procedure.name == "main" or not variable.procedure.interface_block:
            insert_variable_precision_specification_to_allocatable(variable)

    # Truncate non allocatable that appear in a namelist
    for variable in na_in_namelist:
        if variable.procedure.name == "main" or not variable.procedure.interface_block:
            insert_variable_precision_specification_to_namelist_parameter(variable, vault)

    # # Truncate variable of custom data type with rpe member
    # for variable in not_main_rpe_member:
    #     if not isinstance(variable.procedure, BasicStructures.DerivedType) and variable.intent != "in":
    #         insert_variable_precision_to_output_dummy_with_rpe_member(variable, var_counter, vault)

    # Truncate subroutine dummies with intent out (cut just after declaration)
    for variable in not_main:
        if not isinstance(variable.procedure, Procedure.DerivedType) and variable.intent != "in" and not variable.procedure.interface_block:
            insert_variable_precision_to_output_dummy(variable)

    # Truncate after subroutine calls for actual arguments with intent out
    insert_variable_precision_after_subroutine_call(vault)

    # Insert a function for each module, where module variables will be assigned and id and a precision
    insert_variable_precision_to_main_variable(main, vault, main_module)


def _insert_check(if_condition: str, module_line: str, var_id: int, check=True):
    """
    Insert a debugging check that stops execution if a variable
    assigned 3 significant bits is encountered.

    Parameters:
        if_condition (str): Existing conditional statement, if any.
        module_line (str): Source code line to modify.
        var_id (int): Unique identifier of the variable.
        check (bool, optional): Whether to enable the check. Defaults to True.

    Returns:
        str: Source code line with the debugging check added.
    """
    # This function is intended for debug only, usually we don't want these lines to be in the code
    if not check:
        module_line
    # If an if condition is present, add the check to this
    if if_condition.strip():
        # Remove the last parenthesis
        if_condition = if_condition.strip()[:-1]
        # Complete if statement and add print
        if_condition += " .and. emulator_variable_precisions(%i) == 3)" % var_id
    else:
        # Create if condition
        if_condition = "    IF(emulator_variable_precisions(%i) == 3)" % var_id

    # Insert conditional check and print
    module_line += "\n" + if_condition + " ERROR STOP %i" % var_id
    return module_line


def _add_argument_truncation(subprogram_call: 'CallManager.SubprogramCall'):
    """
    Insert precision assignments and truncation statements for RPE
    arguments that may be modified by a subprogram call.

    Parameters:
        subprogram_call (SubprogramCall): Subprogram call object containing the actual
            and dummy arguments.

    Returns:
        str: Source code line with the added truncation statements.

    Raises:
        IntentOutError: If a modifiable argument is not associated
            with a variable.
    """
    # Check the intent and type of the arguments
    variables_to_truncate = []
    for arg, dummy_a in zip(subprogram_call.arguments, subprogram_call.dummy_arguments):
        # Do not check non real variables or var that correspond to an intent in dummy
        if arg.type != 'rpe_var' or dummy_a.intent == 'in':
            continue
        # The var can not be None: since the intent is out, must be a single var
        # TODO remove this check, it has been substituted by the check_argument_consistency
        if arg.variable is None:
            raise Error.IntentOutError("The dummy argument %s of procedure %s has intent %s but is used"
                                       "like %s " % (dummy_a.name, dummy_a.procedure.name, dummy_a.intent, arg.name))
        # If id is not yet assigned at this point, it means it does not enter the analysis, skip
        if arg.variable.id is not None:
            variables_to_truncate.append([arg.variable, arg.variable.is_pointer])

    call_to_subroutine = subprogram_call.line_info.line
    for var, is_pointer in variables_to_truncate:
        # if is_pointer:
        #     # Remove indexing to avoid
        #     # error #7835: Record fields or array elements or sections of pointers are not themselves pointers.
        #     if var.count("%"):
        #         indexed_member = var.split("%")[-1]
        #         member_name = BasicFunctions.remove_indexing(indexed_member)
        #         deindexed_var = var.replace(indexed_member, member_name)
        #     else:
        #         deindexed_var = BasicFunctions.remove_indexing(var)
        # call_to_subroutine += "if(associated(%s)) then\n" % deindexed_var
        call_to_subroutine = insert_variable_precision_specification(var,
                                                                     call_to_subroutine,
                                                                     subprogram_call.line_info.if_condition,
                                                                     apply_truncation=True)
        # if is_pointer:
        #     call_to_subroutine += "\nend if"

    return call_to_subroutine


def insert_variable_precision_specification(variable: 'Variable', module_line: str,
                                            if_condition: str="",
                                            member_name: str=None,
                                            apply_truncation: bool=False):
    """
    Adds variable precision specification to a module line, with optional truncation and condition checks.

    Parameters:
        variable (Variable): The variable whose precision is to be specified.
        module_line (str): The module line to which the specification is added.
        if_condition (str, optional): A condition to be applied before the specification (default is "").
        member_name (str, optional): The name of the member to use, if the variable is part of a structure (default is None).
        apply_truncation (bool, optional): Whether to apply truncation to the variable (default is False).

    Returns:
        str: The updated module line with the precision specification.
    """
    # Set the variable to mutable
    variable.is_mutable = True
    # Get name of variable, or of member if specified
    var_name = member_name if member_name else variable.name
    var_id = variable.id
    # if variable.is_pointer and not variable.is_allocatable:
    #     module.lines[insertion_line] += "\nif(associated(%s)) then" % var_name

    # Add variable usage specification
    module_line += "\n" + if_condition + "    variable_is_used(%i) = .true." % var_id

    # Add sbits
    module_line += "\n" + if_condition + "    %s%%sbits = emulator_variable_precisions(%i)" % (var_name, var_id)
    # Insert a check, that ensures that all the truncated variables have been assigned a precision
    # module_line = _insert_check(if_condition, module_line, var_id)

    # Add apply_truncation if is variable declaration or allocation
    if apply_truncation:
        module_line += "\n" + if_condition + "    CALL apply_truncation(%s)" % var_name

    # if variable.is_pointer and not variable.is_allocatable:
    #     module.lines[insertion_line] += "\nend if"
    return module_line


def _get_member_name(arg: str, module: 'Module', line_index: int, vault: 'Vault', variable: 'Variable'):
    """
    Retrieve the name of an RPE variable or member matching a given argument.

    Parameters:
        arg (str): Argument to analyse.
        module (Module): Module containing the argument.
        line_index (int): Index of the source code line.
        vault (Vault): Vault containing the variable information.
        variable (Variable): Variable to match against.

    Returns:
        str or None: Matching variable or member name, without trailing
            indexing, or None if no match is found.
    """
    # Remove leading spaces
    arg = arg.replace(" ", "").strip()

    # Get variable name without indexing (foo(n)%var --> foo%var)
    clean_contents = BasicFunctions.remove_indexing(arg)
    member_type = Getter.get_type_of_contents(clean_contents, module.line_info[line_index].block, vault)

    # Get the variable
    if clean_contents.count("%"):
        var = Getter.get_structure_member(clean_contents, module.line_info[line_index].block, vault)
    else:
        var = vault.get_variable_by_name(clean_contents, module.line_info[line_index].block)

    # Fix only if it's an rpe_var and it's the "same" variable
    if member_type != 'rpe_var' or not variable.is_equal_to(var):
        return None

    return arg.split(variable.name)[0] + variable.name


def insert_variable_precision_specification_to_allocatable(variable: 'Variable'):
    """
    Searches for the allocation of a variable and applies truncation afterward.

    Parameters:
        variable (Variable): The allocatable variable for which precision specification is to be inserted.

    Returns:
        None
    """

    def find_variable(var, li, l, m):
        if re.search(RegexPattern.allocation_variable_name % var.name, l, re.I):
            # Check that we did not match a member with the same name: a_i will also match %a_i
            if re.search(RegexPattern.allocation_member_name % var.name, l.replace(" ", ""), re.I):
                return False

            m.lines[li] = insert_variable_precision_specification(var, m.lines[line_index], apply_truncation=True)
            m.update_lineinfo()
            return True

    if variable.procedure.name == 'main':
        # Search in all modules
        for module in [variable.module] + variable.procedure.module.used_by:
            for line_index, line in enumerate(module.lines):
                # Variables can be allocated just inside subprograms
                if not module.line_info[line_index].block.name == 'main':
                    if find_variable(variable, line_index, line, module):
                        return
    else:
        # Just search where the variable is defined
        module = variable.module
        lines = [[i, l.unconditional_line] for i, l in enumerate(module.line_info)
                 if l.block.name == variable.procedure.name]
        for line_index, line in lines:
            if find_variable(variable, line_index, line, module):
                return


def _find_member_allocation(_module_lines: list[str], _var_name: str, _member_name: str):
    """
    Find the allocation statement of a derived type member.

    Parameters:
        _module_lines (list[str]): Source code lines to search.
        _var_name (str): Name of the parent variable.
        _member_name (str): Name of the member to find.

    Returns:
        tuple: Line index and member name without trailing indexing,
            or (None, None) if not found.
    """
    for index, line in enumerate(_module_lines):
        if re.search(RegexPattern.allocation_variable_name % _var_name, line, re.I):
            # Get the arguments from ALLOCATE, avoiding any possible extra call or IF statement inline
            arguments = CallManager.find_call_arguments(BasicFunctions.remove_if_condition(line))
            for arg in arguments:
                cleaned_arg = BasicFunctions.remove_indexing(arg)
                if re.search(RegexPattern.name_occurrence % _member_name, cleaned_arg, re.I):
                    # Return line and allocation removing index of the member
                    return index, arg.split(_member_name)[0] + _member_name
    return None, None


def insert_variable_precision_specification_to_allocatable_member(variable: 'Variable', counter_object, vault: 'Vault'):
    """
    Searches for allocatable members of a variable's type and applies precision truncation to them.

    Parameters:
        variable (Variable): The variable whose allocatable members will be processed.
        counter_object: The counter for assigning unique IDs to members.
        vault (Vault): The vault containing the variables and modules.

    Returns:
        None
    """
    def _condition(var, structure):
        # Is an rpe member of the encompassing structure with the pointer or allocatable attribute
        if var.type == 'rpe_var':
            if var.is_member_of and var.is_member_of.lower() == structure and (var.is_allocatable or var.is_pointer):
                return True
        return False

    allocatable_members = [var for var in vault.variables if _condition(var, variable.type.lower())]
    for member in allocatable_members:
        for module in [variable.module] + variable.procedure.module.used_by:
            line_index, member_allocation = _find_member_allocation(module.lines, variable.name, member.name)
            if line_index:
                # Set member id if it was not set yet
                if member.id is None:
                    member.id = counter_object.count
                    counter_object.up()
                # Cut member precision
                module.lines[line_index] = insert_variable_precision_specification(member, module.lines[line_index],
                                                                                   member_name=member_allocation,
                                                                                   apply_truncation=True)
                module.update_lineinfo()
                # Search for next member allocation
                break


def insert_variable_precision_specification_to_namelist_parameter(variable: 'Variable', vault: 'Vault'):
    """
    Inserts variable precision specification to a namelist parameter in the corresponding module.

    Parameters:
        variable (Variable): The variable to be processed.
        vault (Vault): The vault containing the modules and variables.

    Returns:
        None
    """
    module = vault.modules[variable.appears_in_namelist[0]]
    for index, line in enumerate(module.lines):
        pattern3 = r"read *\(.*\b%s\b" % variable.appears_in_namelist[1]
        if re.search(pattern3, line, re.I):
            break
    module.lines[index] = insert_variable_precision_specification(variable, module.lines[index], apply_truncation=True)
    module.update_lineinfo()


def _find_name_to_cut(line: str, variable: 'Variable', member: 'Variable'):
    """
    Determine the member reference to use for precision truncation,
    preserving the indexing of the parent variable when applicable.

    Parameters:
        line (str): Source code line containing the variable.
        variable (Variable): Parent variable.
        member (Variable): Derived type member to truncate.

    Returns:
        str: Member reference to truncate.

    Raises:
        ExceptionNotManaged: If the parent variable cannot be located.
    """
    # Case in which a variable was inside a do loop or a where statement
    if variable.dimension == 0 or not line.count(variable.name):
        return variable.name + "%" + member.name
    # Try to find de exact variable call
    start_of_name = re.search(RegexPattern.name_occurrence % variable.name, line, re.I)
    if start_of_name:
        start_of_name = start_of_name.start()
    else:
        raise Error.ExceptionNotManaged("Name should be here")

    var_name = line[start_of_name:].split(member.name)[0]
    return var_name + member.name


def insert_variable_precision_to_output_dummy_with_rpe_member(variable, counter_object, vault):
    """
    Inserts variable precision specification for an rpe member in the output dummy.

    Parameters:
        variable (Variable): The variable to be processed.
        counter_object: The counter for assigning ids.
        vault (Vault): The vault containing the variables and modules.

    Returns:
        None
    """
    def _condition(var, struct):
        # Is an rpe member of the encompassing struct with the pointer or allocatable attribute
        if var.type == 'rpe_var':
            if var.is_member_of and var.is_member_of.lower() == struct and not (var.is_allocatable or var.is_pointer):
                return True
        return False

    rpe_members = [var for var in vault.variables if _condition(var, variable.type.lower())]
    for member in rpe_members:
        module, insert_line, condition = find_first_use_of_member(variable, member)
        if module:
            # Check that this member was not assigned when used in another variable
            if member.id is None:
                member.id = counter_object.count
                counter_object.up()
            first_use_line = module.lines[insert_line + 1]
            member_name = _find_name_to_cut(first_use_line, variable, member)
            # Cut member precision
            module.lines[insert_line] = insert_variable_precision_specification(member, module.lines[insert_line],
                                                                                condition,
                                                                                member_name=member_name,
                                                                                apply_truncation=True)
            module.update_lineinfo()
        else:
            warnings.warn("Variable %s not found %s in routine %s" % (
                variable.name, variable.procedure.module.name, variable.procedure.name))


def insert_variable_precision_after_subroutine_call(vault: 'Vault'):
    """
    Inserts truncation statements after each subroutine call for variables with intent 'out'.

    Parameters:
        vault (Vault): The vault containing the subprogram calls.

    Returns:
        None
    """
    for subprogram_call in vault.dictionary_of_calls.values():
        # No need to check function, inputs are ~copied, and sbits member will stay constant
        if isinstance(subprogram_call[0].subprogram, Subprogram.Function):
            continue
        for call in subprogram_call:
            if call.block.interface_block:
                continue
            module = call.block.module
            line_number = call.line_info.line_number
            # Update calls
            line_plus_truncation = _add_argument_truncation(call)
            if line_plus_truncation is not None:
                module.lines[line_number] = line_plus_truncation


def add_val_to_argument(argument: str, string: str):
    """
    Replaces occurrences of the argument with its '%val' version in the string.

    Parameters:
        argument (str): The argument to be replaced.
        string (str): The string where the replacement occurs.

    Returns:
        str: The string with the replaced argument.
    """
    string = replace_variable_exact_match(argument, argument + "%val", string)
    return string


def add_rpe_var_to_argument(argument: str, string: str):
    """
    Wrap an argument in an rpe_var constructor with a precision
    specifier of -1.

    Parameters:
        argument (str): Argument to convert.
        string (str): Source code string containing the argument.

    Returns:
        str: Source code string with the RPE constructor applied.
    """

    new_argument = f"rpe_var({argument.strip()}, -1)"
    return replace_variable_exact_match(argument, new_argument, string)


def add_rpe_real_member_to_argument(argument: str, string: str):
    """
    Replaces occurrences of the argument with its '%val' version in the string, handling hardcoded arrays.

    Parameters:
        argument (str): The argument to be replaced.
        string (str): The string where the replacement occurs.

    Returns:
        str: The string with the replaced argument.
    """
    hardcoded_array = []
    if NatureDeterminer.is_hardcoded_array(argument, hardcoded_array):
        for arg in hardcoded_array:
            string = replace_variable_exact_match(arg, arg + "%val", string)
        return string
    return replace_variable_exact_match(argument, argument + "%val", string)


def add_rpe_to_argument(argument: str, string: str, module: 'Module', is_pointer: bool=False):
    """
    Adds an 'rpe' or 'rpe_ptr' cast to the argument in the string if not already cast.

    Parameters:
        argument (str): The argument to be cast.
        string (str): The string where the replacement occurs.
        module (Module): Module where the string is from.
        is_pointer (bool, optional): Whether to use 'rpe_ptr' for pointer types. Defaults to False.

    Returns:
        str: The string with the casted argument.
    """
    if is_pointer:
        cast_rpe = 'rpe_ptr(%s)'
    else:
        cast_rpe = 'rpe(%s)'
    # Check we are not casting more than once
    if not string.count(cast_rpe % argument) == string.count(argument):
        if NatureDeterminer.is_hardcoded_array(argument):
            string = string.replace(argument, add_rpe_to_array_arguments(argument, module))
        else:
            string = replace_variable_exact_match(argument, cast_rpe % argument, string)
    return string


# Transforms a number in an rpe variables =>  1.0 in rpe( 52, 1.0). Used to fix parameters assignation
def add_rpe_type_constructor(argument: str, string: str, module: 'Module'):
    """
    Adds an 'rpe' constructor to the argument in the string, handling reshapes and arrays.

    Parameters:
        argument (str): The argument to be cast.
        string (str): The string where the replacement occurs.
        module (Module): Module where the string comes from.

    Returns:
        str: The string with the rpe constructor applied.
    """
    # Deal with cases of array or reshape functions
    if re.search(r"\breshape\b|= *\[.*\]", argument, re.I):
        # List the arguments inside the RESHAPE function and avoid adding the cast to dimensions
        argument = CallManager.find_call_arguments(argument)[0]
        return replace_variable_exact_match(argument, add_rpe_to_array_arguments(argument, module), string)
    if re.search(r"\(/.*/\)|\[.*\]", argument):
        # Add rpe constructor to all numbers inside the array
        return replace_variable_exact_match(argument, add_rpe_to_array_arguments(argument, module), string)

    return replace_variable_exact_match(argument, "rpe_var( 52, " + argument + ")", string)


def add_real_to_argument(argument: str, string: str, precision: str=VariablePrecision.real_id["wp"]):
    """
    Adds 'real' type casting with specified precision to the argument in the string if not already cast.

    Parameters:
        argument (str): The argument to be cast.
        string (str): The string where the replacement occurs.
        precision (str, optional): The precision to apply. Defaults to VariablePrecision.real_id["wp"].

    Returns:
        str: The string with the real-cast argument.
    """
    # Check we are not casting more than once or fixing an arg already fixed
    precision = ", " + precision
    if string.count("real(" + argument + precision + ")") == string.count(argument):
        return string

    # # Avoid add real to all array element if is an array with a loop
    # if NatureDeterminer.is_an_hardcoded_array(argument) and \
    #         not NatureDeterminer.is_an_hardcoded_array_with_loop(argument):
    #     new_arg = add_real_to_array_arguments(argument)
    #
    # else:
    new_arg = "real(" + argument + precision + ")"

    string = replace_variable_exact_match(argument, new_arg, string)
    return string


def add_real_to_array_arguments(argument: str):
    """
    Casts each element of the array argument to 'real' with 'wp' precision.

    Parameters:
        argument (str): The array argument to be cast.

    Returns:
        str: The array argument with each element cast to 'real(wp)'.
    """
    simple_array = argument.replace("(/", "")
    simple_array = simple_array.replace("/)", "")
    clean_numbers = CallManager.find_call_arguments("(" + simple_array + ")")
    # Open the array
    ret_val = "(/"
    for number in clean_numbers:
        # Cast all array numbers
        ret_val += "real(" + number + " , wp), "
    # Remove last comma and closes array
    ret_val = ret_val[:-2] + "/)"
    return ret_val


def add_rpe_to_array_arguments(argument: str, module: 'Module'):
    """
    Casts each element of the array argument to 'rpe_var( 52, ... )'.

    Parameters:
        argument (str): The array argument to be cast.
        module (Module): Module the arguments are found in.

    Returns:
        str: The array argument with each element cast to 'rpe_var( 52, ... )'.
    """
    if re.search(RegexPattern.hardcoded_array_parenthesis, argument): arg1, arg2 = "(/", "/)"
    if re.search(RegexPattern.hardcoded_array_brackets, argument): arg1, arg2 = "[", "]"

    simple_array = argument.replace(arg1, "")
    simple_array = simple_array.replace(arg2, "")
    clean_numbers = CallManager.find_call_arguments("(" + simple_array + ")")
    # Open the array
    ret_val = arg1
    for number in clean_numbers:
        # Cast all array numbers. It could happen that the elements are variables instead of numbers. In this case,
        # we should check if they are rpe_vars and if so, add %val or simply dont add the rpe_var() thing??
        # Duda: if we don't add rpe_var, the number of bits might not match the number of bits of the array!
        if not NatureDeterminer.is_a_number(number):
            # We need to look for the variable type
            variable_types = {var.type for var in module.variables+module.accessible_var+module.indirect_accessible_var if var.name == number}
            if len(variable_types) > 1:
                raise Error.ExceptionNotManaged("Oh Oh. Specify more on the variable we are looking for by providing the procedure as argument or something.")
            if next(iter(variable_types)) == 'rpe_var':
                number += '%val'
        ret_val += "rpe_var( 52, " + number + " ), "
    # Remove last comma and closes array
    ret_val = ret_val[:-2] + arg2
    return ret_val


def replace_variable_exact_match(piece_to_replace: str, replacement: str, string: str):
    """
    Replaces exact occurrences of a variable in the string, ensuring no internal replacements occur.

    Parameters:
        piece_to_replace (str): The variable to be replaced.
        replacement (str): The replacement for the variable.
        string (str): The string where the substitution occurs.

    Returns:
        str: The string with the exact replacement applied.
    """
    # Before performing the substitution mask strings to avoid substitution inside them
    dict_of_substitutions = {}
    string = MaskCreator.mask_literal(string, dict_of_substitutions)

    # Mask the keyword if the argument is passed with the same name as the keyword
    string = MaskCreator.mask_keyword(string, piece_to_replace, dict_of_substitutions)
    # Perform substitution, escaping the string
    string = re.sub(RegexPattern.escape_string(piece_to_replace), replacement, string)
    # Substitute back masked objects
    string = MaskCreator.unmask_from_dict(string, dict_of_substitutions)

    if not string.count(replacement):
        pass
        # raise Error.ExceptionNotManaged("Impossible substitution: %s in line %s" % (replacement, piece_to_replace))

    return string


def find_subprogram_lines(subprogram: Subprogram, module: 'Module'=None):
    """
    Finds the lines in a module corresponding to the start and end of a subprogram.

    Parameters:
        subprogram (Subprogram): The subprogram whose lines are to be found.
        module (Module, optional): The module to search in. Defaults to None, in which case the subprogram's module is used.

    Returns:
        tuple: A tuple containing the module and a list with the start and end line indices of the subprogram.

    Raises:
        Error.ProcedureNotFound: If the subprogram is not found in the module or its header files.
    """
    indices = []

    if module is None:
        module = subprogram.module
    begin_pattern = RegexPattern.subprogram_name_declaration % subprogram.name
    end_pattern = RegexPattern.subprogram_name_end_declaration % subprogram.name
    # First find the subprogram body inside the module
    for index, line in enumerate(module.lines):
        # If it's the start or end of the subprogram
        line = BasicFunctions.remove_comments(line)
        if re.search(begin_pattern, line, re.I):
            indices.append(index)
            # End of the program was hit
            if re.search(end_pattern, line, re.I):
                break
    if not len(indices):
        for h in module.header_files:
            try:
                return find_subprogram_lines(subprogram, h)
            except Error.ProcedureNotFound:
                continue
        raise Error.ProcedureNotFound(" Procedure %s not found" % subprogram.name)
    # In case more than one start/end index was found:
    #
    #   #if defined key_agrif
    #      RECURSIVE SUBROUTINE stp_MLF( )
    #         INTEGER             ::   kstp   ! ocean time-step index
    #   #else
    #      SUBROUTINE stp_MLF( kstp )
    #         INTEGER, INTENT(in) ::   kstp   ! ocean time-step index
    #   #endif
    #
    # return the broader range
    return module, [indices[0], indices[-1]]


## PRIVATE

def insert_variable_precision_to_main_variable(in_main: list['Variable'], vault: 'Vault', main_module: str):
    """
    Generate subroutines to assign and truncate the precision of global
    RPE variables, and insert their calls into the main module.

    Parameters:
        in_main (list[Variable]): Global RPE variables to process.
        vault (Vault): Vault containing the modules and variables.
        main_module (str): Name of the module where precision
            initialization calls are inserted.
    """
    subroutine_calls = ""
    used_module_list = []
    for module in vault.modules.values():
        if not module.rpe_file:
            continue
        
        module_variables = [v for v in in_main if v.module == module]
        # There are no rpe global variable in this module: skip
        if not module_variables:
            continue
        # Update line info, not updated after insert truncation to sbr
        module.update_lineinfo()

        # Name of the subroutine must be different for each module
        subroutine_name = "assign_sbits_" + module.name

        # Write text for the subroutine
        subroutine_text = "\n    implicit none"
        for var in module_variables:
            # Add the assignation in the subroutine call
            subroutine_text += insert_variable_precision_specification(var, "", apply_truncation=True)

        subroutine = "SUBROUTINE " + subroutine_name + "".join(subroutine_text) + "\nEND SUBROUTINE " + subroutine_name

        # We look for the implicit none index before adding the subroutine (as it also contains an `implicit none statement`)
        implicit_none_index = next((i for i, line in enumerate(module.lines) if re.search(r"implicit\s+none", line, re.I)), None)

        # Now we look for the contains index, and add the subroutine where needed
        contain_index = len(module.lines)
        for line_index, line in enumerate(module.lines):
            # Insert the subroutine as first subprogram of the module
            if re.search(RegexPattern.name_occurrence % "contains", line, re.I):
                contain_index = line_index
                module.lines[contain_index+1] = subroutine + "\n" + module.lines[contain_index+1]
                break
        # If the module just contains variables declaration add contain statement before the module ends
        if contain_index == len(module.lines):
            contain_index = -1
            module.lines[contain_index] = "CONTAINS\n" + subroutine + "\n" + module.lines[contain_index]

        # Now, we use the `implicit_none_index` to write the PUBLIC statement in:
        if implicit_none_index is not None:
            if not re.match(r"\s*program\s+", module.lines[0], re.I):
                module.lines[implicit_none_index] += "\nPUBLIC " + subroutine_name
        else:
            # If no "implicit none" statement is found, we insert the subroutine after CONTAINS
            module.lines[contain_index] = "\nPUBLIC " + subroutine_name + "\n" + module.lines[contain_index]

        # executable_part_index = module.main.executable_part()
        # Just before the contains statement include the declaration of function as public
        #module.lines[contain_index] = "PUBLIC " + subroutine_name + "\n" + module.lines[contain_index]
        module.lines[contain_index] = module.lines[contain_index]
        # module.lines[executable_part_index] = "PUBLIC " + subroutine_name + "\n" + module.lines[contain_index]
        module.update_module_lines()
        # Store all subroutine names that will be call in the main module/program
        subroutine_calls += "CALL " + subroutine_name + "\n"
        # Store modules names, they will be added to the use statement of the main module/program
        if not re.match(r"\s*program\s+", module.lines[0], re.I):
            used_module_list.append(module)

    # insert_module = vault.modules['nemogcm']
    #Trying to find the main module:
    unused_modules = [mod for mod in vault.modules.values() if not mod.used_by]
    insert_module = None
    if len(unused_modules) == 1:
        module_type = re.match(r"\s*(module|program)\s+", unused_modules[0].lines[0], re.I)
        if module_type and module_type.group(1).lower() != "program":
            insert_module = unused_modules[0]
    #TODO: Find a better non hardcoded way of solving this with NEMO.
    # if insert_module is None:
    elif [m for m in unused_modules if m.name == "nemogcm"]:
        insert_module = vault.modules['nemogcm']
    # If the preprocessed files include the main program nemo, then nemogcm is not unused anymore. Adding it here just to be safe.
    elif [m for m in unused_modules if m.name == "nemo"]:
        insert_module = vault.modules['nemo']
    elif "dummy_module" in vault.modules:  # This is mainly for tests
        insert_module = vault.modules['dummy_module']

    # If there is no module to import, we finish here
    if insert_module is None and not main_module:
        print("WARNING: No main program found; skipping module insertion.")
        return None
    elif main_module:
        insert_module = vault.modules[main_module]

    # Here, we try to find the proper place to insert the calls to asign sbits
    # This should happen after all variable declarations
    declaration_lines = [i for i, l in enumerate(insert_module.lines) if re.search(RegexPattern.variable_declaration , l, re.I)]

    if declaration_lines:
        line_index = declaration_lines[-1]
    else:
        line_index = 1

    subroutine_calls = "CALL read_variable_precisions\n" + subroutine_calls
    insert_module.lines[line_index] += "\n" + subroutine_calls

    # We need to insert the use statement after the last use statement, or before the implicit none statement
    try:
        # If there are use statements, insert after the last one (we add 1 because we subtract 1 in the next line)
        line_index = [i for i, l in enumerate(insert_module.lines) if re.match(r"\s*use\s+", l, re.I)][0]
    except IndexError:
        # If there are no use statements, insert before the implicit none statement
        line_index = next((i for i, l in enumerate(insert_module.lines) if re.search(r"implicit\s+none", l, re.I)), 1)
    # Add line before the index line we found

    # We only need to import modules that have not been imported before
    used_module = "\n".join([f"USE {mod.name}, only : assign_sbits_{mod.name}" for mod in used_module_list
                             if mod.rpe_file and mod not in insert_module.accessible_mod])
    insert_module.lines[line_index-1] += "\n" + used_module + "\n"

    # TODO: this it does not take into account the new sbr, so after this call all lineinfo will be wrong,
    # here info lines should be recreated,
    # but this is very expensive, and we are not going to use it anymore at this point
    insert_module.update_module_lines()

def _find_sbits_insertion_line(module_lines: list):
    """
    Looks for the line index where the sbits assignation and truncation should be inserted. No executable should
    be placed before variable and interface declarations!

    Parameters:
        module_lines (list): list containing all the [index, line] of the module to be modified.
    
    Returns:
        int: index of line where we should add the statements.
    """
    contains_index = next((i for i, l in module_lines if "CONTAINS" in l.upper()), module_lines[-1][0]+1)
    last_variable_declaration = next((i for i, l in reversed(module_lines) if "::" in l and i < contains_index), -1)
    last_interface_declaration = next((i for i, l in reversed(module_lines) if i < contains_index and
                                      re.search(r"end\s+interface", l, re.I)), -1)
    # We also need to check we are not adding the sbits declarations before a statement function declaration, as these
    # are still part of the declarations block
    first_executable_line = next((i for i, l in module_lines if i < contains_index and
                                  NatureDeterminer.is_executable_statement(l)), -1)
    # We select the highest index between the last variable declarations and last end interface statement
    return max(last_variable_declaration, last_interface_declaration, first_executable_line-1)

def insert_variable_precision_to_output_dummy(variable: 'Variable'):
    """
    Inserts truncation for dummy arguments in the output, searching for the first line of code after variable declarations.
    Adds truncation logic to the first line of code in the subprogram where no variables are declared, handling optional variables
    with a conditional check for their presence.

    Parameters:
        variable (Variable): The variable for which truncation is to be added.

    Returns:
        None
    """
    module = variable.procedure.module
    lines = [[i, l.unconditional_line] for i, l in enumerate(module.line_info)
             if l.block.name == variable.procedure.name]
    # Insert the use statement just after variables declaration
    line_number = _find_sbits_insertion_line(lines)
    if variable.is_optional:
        condition = "IF ( PRESENT(%s) )" % variable.name
    else:
        condition = ""
    module.lines[line_number] = insert_variable_precision_specification(variable, module.lines[line_number], condition,
                                                                        apply_truncation=True)
    module.update_lineinfo()


def find_first_use_of_member(variable: 'Variable', member: 'Variable'):
    """
    Finds the first use of a member variable in a subprogram, skipping declarations, implicit statements, and use statements.

    Searches through the subprogram lines after the declaration to find the first occurrence of the member variable,
    considering loops and where statements to avoid incorrect matches.

    Parameters:
        variable (Variable): The parent variable whose member's usage is being tracked.
        member (Variable): The member variable to search for.

    Returns:
        tuple: The module and line index where the member is first used, along with any condition string if present.
    """
    # Is it possible that var.module != subprogram.module?!
    subprogram = variable.procedure
    module = subprogram.module

    # pattern = '(^|\W+)%s(\W+|$)' % variable.name
    loop_level = 0
    loop_start = None
    where_level = 0
    where_statement_start = None

    # Find start and end of subprogram declaration
    module, indices = find_subprogram_lines(subprogram)

    # Search for first use, avoiding subprogram declaration and end lines
    # We will need to add indices[0] - 1 to the line_index return value since that's our starting index
    for line_index, line in enumerate(module.lines[indices[0] + 1:indices[1]]):
        # Skip all declarations to avoids false positive that will block compilation.
        if line.count("::") or line.lower().count("implicit none") or line.find("use ") == 0:
            continue

        # Scroll subprogram's lines searching for the first use
        if re.search(RegexPattern.name_occurrence % variable.name, line, re.I):
            # # Check the variable is not mentioned in a ".NOT.PRESENT" or in a =PRESENT(var) statement
            # if _check_if_condition(line, variable.name):
            #     continue
            if re.search(RegexPattern.name_occurrence % member.name, line, re.I):
                # Avoid lines in which de var is used to select a case
                if re.search(r"SELECT CASE", line, re.I):
                    continue
                if re.search(r'^\s*if\s*\(', line, re.I):
                    condition = BasicFunctions.close_brackets(line)
                else:
                    condition = ""
                # The variable is found: : return line -1, because it will be inserted at the end of that line
                if where_level > 0:
                    # Inside a where statement, return line before where statement starts
                    return module, indices[0] + where_statement_start, condition
                else:
                    # In a (nested) loop, return the line before loop starts
                    if loop_level > 0:
                        return module, indices[0] + loop_start, condition
                    # On a normal line
                    else:
                        return module, indices[0] + line_index, condition
        # Whenever a 'do loop' starts increment nesting index
        elif re.search(RegexPattern.do_loop, line, re.IGNORECASE):
            if loop_level == 0:
                loop_start = line_index
            loop_level += 1
        # Whenever a 'do loop' ends decrement nesting index
        # This way match bot the expression 'end do' and 'enddo' but excludes matches like 'enddo loop_name'
        elif re.search(RegexPattern.end_do_loop, line, re.IGNORECASE):
            loop_level -= 1
        # Do the same for where statement
        elif line.lower().strip().find("where") == 0:
            if where_level == 0:
                where_statement_start = line_index
            where_level += 1
        elif line.lower().strip().find("end where") == 0:
            where_level -= 1
    # The variable was not found in the subroutine
    return None, None, None


def _check_if_condition(line: str, var_name: str):
    """
    Check whether a line tests the presence or absence of an optional
    variable in the supported PRESENT expressions.

    Parameters:
        line (str): Source code line to analyse.
        var_name (str): Name of the variable to check.

    Returns:
        bool: True if a matching presence check is found, False otherwise.
    """
    condition, line = BasicFunctions.split_if_condition(line)
    if condition:
        arg = CallManager.find_call_arguments(condition)
        for i_arg in arg:
            if re.search(r"\.NOT\.\s*PRESENT\s*\(\s*%s" % var_name, i_arg, re.I):
                return True
    if re.search(r'=\s*PRESENT\s*\(\s*%s\s*\)' % var_name, line, re.I):
        return True
    return False


def _in_which_type_definition(_line: str, type_def: str | None):
    """
    Track the current derived type definition while processing source
    code lines.

    Parameters:
        _line (str): Source code line to analyse.
        type_def (str or None): Name of the current derived type.

    Returns:
        str or None: Name of the active derived type, or None if outside
            a type definition.
    """
    _line = _line.strip().lower()
    _line = MaskCreator.remove_literals(_line)
    _pattern_type = "^ *type[^(].*::(.*)"
    _pattern_type_alt = "^ *type[^(](.*)"
    _pattern_type_end = "^ *end *type"

    # We are changing block
    if type_def is None:
        m = re.match(_pattern_type, _line, re.I)
        if m:
            type_name = m.group(1).strip()
            return type_name
        n = re.match(_pattern_type_alt, _line, re.I)
        if n:
            type_name = n.group(1).strip()
            return type_name
    else:
        m = re.search(_pattern_type_end, _line, re.I)
        if m:
            return None
    return type_def


def split_vars_by_allocatable(variables: list['Variable']):
    """
    Splits the variables into two lists: one with allocatable or pointer variables, and the other
    with the remaining variables.

    Parameters:
        variables (list[Variable]): List of variables to split.

    Returns:
        tuple: Two lists, the first containing allocatable or pointer variables, and the second containing the rest.
    """
    allocatables = [var for var in variables if (var.is_allocatable or var.is_pointer)]
    return allocatables, list(set(variables) - set(allocatables))


def split_by_appearance_in_namelist(variables: list['Variable']):
    """
    Splits the variables into two lists: one with variables that appear in a namelist and the other with those that do not.

    Parameters:
        variables (list[Variable]): List of variables to split.

    Returns:
        tuple: Two lists, the first containing variables in a namelist, and the second containing those not in a namelist.
    """
    in_namelist = [var for var in variables if var.appears_in_namelist]
    not_in_namelist = [var for var in variables if not var.appears_in_namelist]
    return in_namelist, not_in_namelist


def split_vars_by_main(variables: list['Variable'], vault: 'Vault'):
    """
    Splits variables based on whether they are in the 'main' procedure or not, and further categorizes non-main variables by 
    their association with derived types that contain RPE members.

    Parameters:
        variables (list[Variable]): List of variables to split.
        vault (Vault): Object containing the global variables.

    Returns:
        tuple: Three lists, the first containing non-main variables with RPE members, 
               the second containing non-main variables without RPE members, 
               and the third containing variables in the main procedure.
    """
    import AutoRPE.UtilsRPE.Classes.Procedure as Procedure
    # Get all variables not declared global
    not_in_main = [var for var in variables if var.procedure.name != "main"]
    # At this point all variables in main with allocatable or namelist have been excluded
    in_main = [var for var in variables if var.procedure.name == "main"]
    # Get all the structures not declared in main, that has a rpe member
    type_with_rpe_member = list(set([a.is_member_of.lower() for a in not_in_main if a.is_member_of]))
    # Get all the variables, non global, that has such a type
    not_in_main_rpe_member = [var for var in vault.variables if var.type and var.type.lower() in type_with_rpe_member
                              and not var.procedure.name == 'main']
    # Remove members from non global variables
    not_in_main = [v for v in not_in_main if not v.is_member_of and
                   v.intent != "in" and
                   not isinstance(v.procedure, Procedure.DerivedType)]

    return not_in_main_rpe_member, not_in_main, in_main

def import_module(vault: 'Vault', module: 'Module', kind_specifier: 'Variable'):
    """
    Imports the needed precision module (module where the different kind specifiers are declared)
    into Module. This is needed because in some cases the "USE module, only: var" statement is used,
    and since we have changed the precision of some variables, some used kind-specifiers are not defined
    in the module.

    Parameters:
        vault (Vault): The database containing all modules and variables.
        module (Module): module where we aim to import the precisions-module/kind-specifier
        kind_specifier (Variable): the kind-specifier that needs to be imported.
    """
    precision_module = kind_specifier.module
    # It could be that the variables are imported via "only : var"
    use_only_precision_var = [var for var in module.use_only if var.module == precision_module]
    if use_only_precision_var:
        use_only_precision_var = use_only_precision_var[0]
        # In this case, we just need to modify the line where this variable is imported
        line_index = [indx for indx, line in enumerate(module.lines) if re.search(rf"use\s+\w+\s*,\s*only\s*\:\s*{use_only_precision_var.name}", line, re.I)]
        if line_index:
            # Since we found the line, we just add our kind-specifier
            match = re.search(rf"only\s*\:", module.lines[line_index[0]], re.I)
            module.lines[line_index[0]] = re.sub(rf"{re.escape(match.group(0))}", f"{match.group(0)} {kind_specifier.name},", module.lines[line_index[0]], flags=re.I)
            module.accessible_var.append(kind_specifier)
        else:
            print(f"Could not find line were module {precision_module.name} was imported.")
            return                                                                          
    else:
        # In this case, we just need to add a line importing the module (commented lines) OR kind-specifier!
        # module.lines.insert(1, f"USE {precision_module.name}")
        # module.accessible_mod.append(precision_module)
        module.lines.insert(1, f"USE {precision_module.name}, ONLY: {kind_specifier.name}")
        module.use_only.append(kind_specifier)
