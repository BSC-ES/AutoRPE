import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.BasicStructures as BasicStructures
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.Splitter as Splitter
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.Getter as Getter
import warnings
import re
import itertools
from os.path import join, isfile


def insert_use_rp_emulator_in_function(func_name, module):
    for idx, line in enumerate(module.lines):
        if re.search(RegexPattern.subprogram_name_declaration % func_name, line, flags=re.IGNORECASE):
            module.lines.insert(idx + 1, "USE rp_emulator")
            return


def insert_use_statement(vault):
    # Adding module rp_emulator (in theory adding this to par_kind.f90 should be enough,
    # but theory fails and compiler complains so I'll add it everywhere
    for module in vault.modules:
        module.lines.insert(1, "\nUSE rp_emulator\nUSE read_precisions\n")
        module.rebuild_text()

    # Add USE rp_emulator to the abstract interfaces with rpe_var
    for interface in vault.interfaces_dictionary.values():
        if interface.is_abstract:
            # Check the different subprograms and variables
            for subprogram in interface.subprogram:
                for v in subprogram.variables:
                    if v.type == 'rpe_var':
                        # Add the statement
                        insert_use_rp_emulator_in_function(subprogram.name, interface.module)
                        interface.module.rebuild_text()
                        break


def create_read_precisions_module(path_to_sources, vault=None, target_module=None):
    from os.path import dirname, abspath
    print("\n\nCreating module to read precision namelist...")

    # Create module
    rpe_vars = [var for var in vault.variables if var.type == "rpe_var"]
    ids = [var.id for var in rpe_vars if var.mutable]
    # Path to template is hardcoded
    package_directory = dirname(abspath(__file__))
    filename = package_directory + "/../AdditionalFiles/read_precisions_template"

    with open(filename, "r") as input_file:
        template = input_file.read()
    module = template.replace("%NUMBER_OF_RPE_VARS%", "%i" % max(ids))
    with open(join(path_to_sources, "read_precisions.f90"), "w") as output_file:
        output_file.write(module)

    # Put call into target module
    if target_module:
        if isfile(join(path_to_sources, target_module)):
            with open(join(path_to_sources, target_module), "r") as input_file:
                original_source = input_file.read()

            lines = original_source.split("\n")
            lines.insert(1, "use read_precisions")
            for index, line in enumerate(lines):
                if line.lower().strip() == "private":
                    lines.pop(index)
            original_source = "\n".join(lines)

            with open(join(path_to_sources, target_module), "w") as output_file:
                output_file.write(original_source)
        else:
            warnings.warn("File %s not found in sources.\nUnable to insert read_precisions module")


def add_sbits_to_rpe_variables(vault):
    print("\n\nAssigning significant bits...")

    def condition(v):
        return v.type == "rpe_var" and not v.is_parameter and not v.name.count("tmp_var_")

    var_counter = Counter()

    rpe_variables = [var for var in vault.variables if condition(var) and var.dimension is not None]

    allocatable, non_allocatable = Splitter.split_vars_by_allocatable(rpe_variables)
    # List members with allocatable members
    type_with_allocatable_member = list(set([a.is_member_of.lower() for a in allocatable if a.is_member_of]))

    # Get the list of variables with allocatable members
    var_with_rpe_allocatable_member = [var for var in vault.variables if
                                       var.type.lower() in type_with_allocatable_member]
    # Remove allocatable members from the list of allocatable
    allocatable = [a for a in allocatable if not a.is_member_of]

    # Simple allocatable
    for variable in allocatable:
        insert_variable_precision_specification_to_allocatable(variable, var_counter, vault)

    # All variables with allocatable rpe members
    # for variable in var_with_rpe_allocatable_member:
    #     insert_variable_precision_specification_to_allocatable_member(variable, var_counter, vault)

    # Non allocatable that appear in a namelist
    na_in_namelist, na_not_in_namelist = Splitter.split_by_appearance_in_namelist(non_allocatable)
    for variable in na_in_namelist:
        insert_variable_precision_specification_to_namelist_parameter(variable, var_counter, vault)

    # Return var not declared as global, and divide between simple var and derived type with rpe member
    not_main_rpe_member, not_main, in_main = Splitter.split_vars_by_main(na_not_in_namelist, vault)

    # Insert a function for each module, where module variables will be assigned and id and a precision
    insert_variable_precision_to_main_variable(in_main, var_counter, vault)

    # # Variables with rpe member
    # for variable in not_main_rpe_member:
    #     if not isinstance(variable.procedure, BasicStructures.DerivedType) and variable.intent != "in":
    #         insert_variable_precision_to_output_dummy_with_rpe_member(variable, var_counter, vault)
    # rpe variables, will be cut just after declaration
    for variable in not_main:
        if not isinstance(variable.procedure, BasicStructures.DerivedType) and variable.intent != "in":
            insert_variable_precision_to_output_dummy(variable, var_counter, vault)

    # Adding sbits assignation and apply_truncation after routine calls
    insert_variable_precision_after_subroutine_call(vault)


def _insert_check(if_condition, module_line, id_num, check=True):
    """Once all the unused variables are set to 3 bits,
    this will stop if encounters once such variable, since it means it ended up in the analysis by mistake"""
    # This function is intended for debug only, usually we don't want these lines to be in the code
    if not check:
        module_line
    # If an if condition is present, add the check to this
    if if_condition.strip():
        # Remove the last parenthesis
        if_condition = if_condition.strip()[:-1]
        # Complete if statement and add print
        if_condition += " .and. emulator_variable_precisions(%i) == 3)" % id_num
    else:
        # Create if condition
        if_condition = "    IF(emulator_variable_precisions(%i) == 3)" % id_num

    # Insert conditional check and print
    module_line += "\n" + if_condition + " ERROR STOP %i" % id_num
    return module_line


def _add_argument_truncation(line, subprogram_call):
    # Check the intent and type of the arguments
    if_condition = line[0]
    call_to_subroutine = line[1]
    for s_call in subprogram_call:
        variables_to_truncate = []
        if not s_call.subprogram.is_external:
            for arg, dummy_a in zip(s_call.arguments, s_call.dummy_arguments):
                if dummy_a.intent in ["out", "inout"]:
                    # The var can not be None: since the intent is out, must be a single var
                    if arg.variable is not None:
                        if arg.variable.type == "rpe_var":
                            # If id is not yet assigned at this point, it means it does not enter the analysis, skip
                            if arg.variable.id is None:
                                continue

                            variables_to_truncate.append([arg.variable, arg.variable.is_pointer])
                    else:
                        raise Error.IntentOutError("The dummy argument %s of procedure %s has intent %s but is used "
                                                   "like %s "
                                                   % (dummy_a.name, dummy_a.procedure.name, dummy_a.intent, arg.name))
        else:
            # If the routine is external
            for arg in s_call.arguments:
                # If the argument is not a single var, it can not be intent out/inout, so %sbits will stay constant
                if arg.name.count("%val") and not NatureDeterminer.has_operations(arg.name):
                    # If id is not yet assigned at this point, it means it does not enter the analysis, skip truncation
                    if arg.variable.id is None:
                        continue
                    # Add it to the array of variable to truncate
                    variables_to_truncate.append([arg.variable, arg.variable.is_pointer])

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
            call_to_subroutine = insert_variable_precision_specification(var, call_to_subroutine, if_condition,
                                                                         apply_truncation=True)
            # if is_pointer:
            #     call_to_subroutine += "\nend if"

    return call_to_subroutine


def insert_variable_precision_specification(variable, module_line,
                                            if_condition="",
                                            member_name=None,
                                            apply_truncation=False):
    # Get name of variable, or of member if specified
    var_name = member_name if member_name else variable.name
    id_num = variable.id
    # if variable.is_pointer and not variable.is_allocatable:
    #     module.lines[insertion_line] += "\nif(associated(%s)) then" % var_name

    # Add variable usage specification
    module_line += "\n" + if_condition + "    variable_is_used(%i) = .true." % id_num

    # Add sbits
    module_line += "\n" + if_condition + "    %s%%sbits = emulator_variable_precisions(%i)" % \
                                    (var_name, id_num)
    # Insert a check, that ensures that all the truncated variables have been assigned a precision
    module_line = _insert_check(if_condition, module_line, id_num)

    # Add apply_truncation if is variable declaration or allocation
    if apply_truncation:
        module_line += "\n" + if_condition + "    CALL apply_truncation(%s)" % var_name

    # if variable.is_pointer and not variable.is_allocatable:
    #     module.lines[insertion_line] += "\nend if"
    return module_line


def _get_member_name(arg, module, line_index, vault, variable):
    # Remove leading spaces
    arg = arg.replace(" ", "").strip()

    # Get variable name without indexing (foo(n)%var --> foo%var)
    clean_contents = BasicFunctions.remove_indexing(arg)
    member_type = Getter.get_type_of_contents(clean_contents, module.blocks[line_index], vault)

    # Get the variable
    if clean_contents.count("%"):
        var = Getter.get_structure_member(clean_contents, module.blocks[line_index], vault)
    else:
        var = vault.get_variable_by_name(clean_contents, module.blocks[line_index])

    # Fix only if it's an rpe_var and it's the "same" variable
    if member_type != 'rpe_var' or not variable.is_equal_to(var):
        return None

    return arg.split(variable.name)[0] + variable.name


def insert_variable_precision_specification_to_allocatable(variable, counter_object, vault):
    for module in [variable.module] + variable.procedure.module.used_by:
        for line_index, line in enumerate(module.lines):
            if re.search(RegexPattern.allocation_variable_name % variable.name, line, re.I):
                # Check that we did not match a member with the same name: a_i will also match %a_i
                if re.search(RegexPattern.allocation_member_name % variable.name, line.replace(" ", ""), re.I):
                    continue

                variable.id = counter_object.count
                variable.mutable = True
                counter_object.up()

                module.lines[line_index] = insert_variable_precision_specification(variable, module.lines[line_index],
                                                                                   apply_truncation=True)
                module.rebuild_text()
                module.update_blocks(vault)

                return


def _find_member_allocation(_module_lines, _var_name, _member_name):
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


def insert_variable_precision_specification_to_allocatable_member(variable, counter_object, vault):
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
                    member.mutable = True
                    counter_object.up()
                # Cut member precision
                module.lines[line_index] = insert_variable_precision_specification(member, module.lines[line_index],
                                                                                   member_name=member_allocation,
                                                                                   apply_truncation=True)
                module.rebuild_text()
                module.update_blocks(vault)
                # Search for next member allocation
                break


def insert_variable_precision_specification_to_namelist_parameter(variable, counter_object, vault):
    module = vault[variable.appears_in_namelist[0]]
    read_index = -1
    for index, line in enumerate(module.lines):
        pattern3 = r"read *\(.*\b%s\b" % variable.appears_in_namelist[1]
        if re.search(pattern3, line, re.I):
            read_index = index
            break
    variable.id = counter_object.count
    variable.mutable = True
    counter_object.up()
    module.lines[index] = insert_variable_precision_specification(variable, module.lines[index], apply_truncation=True)
    module.rebuild_text()
    module.update_blocks(vault)


def _find_name_to_cut(line, variable, member):
    # Case in which a variable was inside a do loop or a where statement
    if variable.dimension == 0 or not line.count(variable.name):
        return variable.name + "%" + member.name
    # Try to find de exact variable call
    start_of_name = re.search(RegexPattern.name_occurrence % variable.name, line)
    if start_of_name:
        start_of_name = start_of_name.start()
    else:
        raise Error.ExceptionNotManaged("Name should be here")

    var_name = line[start_of_name:].split(member.name)[0]
    return var_name + member.name


def insert_variable_precision_to_output_dummy_with_rpe_member(variable, counter_object, vault):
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
                member.mutable = True
                counter_object.up()
            first_use_line = module.lines[insert_line + 1]
            member_name = _find_name_to_cut(first_use_line, variable, member)
            # Cut member precision
            module.lines[insert_line] = insert_variable_precision_specification(member, module.lines[insert_line],
                                                                                condition,
                                                                                member_name=member_name,
                                                                                apply_truncation=True)
            module.rebuild_text()
            module.update_blocks(vault)
        else:
            warnings.warn("Variable %s not found %s in routine %s" % (
                variable.name, variable.procedure.module.name, variable.procedure.name))


def insert_variable_precision_after_subroutine_call(vault):
    for module in vault.modules:
        module.update_blocks(vault)
        for _index, line in enumerate(module.lines):
            # Returns arguments of subprograms call and corresponding type and dummy
            temporal_call = BasicFunctions.split_if_condition(line)
            # These are function introduced by rpe, thus not preset in the database
            if re.search(RegexPattern.name_occurrence % "CALL apply_truncation", temporal_call[1]) or \
               re.search(r'CALL assign_sbits_\w+', temporal_call[1]):
                continue
            try:
                subroutine_calls = \
                    CallManager.get_procedure_inline(temporal_call[1], vault, module.blocks[_index],
                                                     only_subroutine=True)
            except Error.ProcedureNotFound as procedure:
                raise Error.ProcedureNotFound(procedure.args)

            # If something was found check is using a rpe variable
            if subroutine_calls:
                module.lines[_index] = line.replace(temporal_call[1],
                                                    _add_argument_truncation(temporal_call, subroutine_calls))
        module.rebuild_text()
        module.update_blocks(vault)


# End fo rpe insertion


def add_val_to_argument(argument, string):
    string = replace_variable_exact_match(argument, argument + "%val", string)
    return string


def add_rpe_real_member_to_argument(argument, string):
    if NatureDeterminer.is_an_hardcoded_array(argument):
        for arg in Splitter.split_hardcoded_array(argument):
            string = replace_variable_exact_match(arg, arg + "%val", string)
        return string
    return replace_variable_exact_match(argument, argument + "%val", string)


def add_rpe_to_argument(argument, string):
    # Check we are not casting more than once
    if not string.count("rpe(" + argument + ")") == string.count(argument):
        if NatureDeterminer.is_an_hardcoded_array(argument):
            string = string.replace(argument, add_rpe_to_array_arguments(argument))
        else:
            string = replace_variable_exact_match(argument, "rpe(" + argument + ")", string)
    return string


# Transforms a number in an rpe variables =>  1.0 in rpe( 52, 1.0). Used to fix parameters assignation
def add_rpe_type_constructor(argument, string):
    # Deal with cases of array or reshape functions
    if argument.count("RESHAPE") or re.search(r"= *\[.*\]", argument):
        # List the arguments inside the RESHAPE function and avoid adding the cast to dimensions
        argument = CallManager.find_call_arguments(argument)[0]
        return replace_variable_exact_match(argument, add_rpe_to_array_arguments(argument), string)
    if argument.count("(/"):
        # Add rpe constructor to all numbers inside the array
        return replace_variable_exact_match(argument, add_rpe_to_array_arguments(argument), string)

    return replace_variable_exact_match(argument, "rpe_var( 52, " + argument + ")", string)


def add_real_to_argument(argument, string, precision=VariablePrecision.real_id["wp"]):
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


def add_real_to_array_arguments(argument):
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


def add_rpe_to_array_arguments(argument):
    if re.search(RegexPattern.hardcoded_array_parenthesis, argument): arg1, arg2 = "(/", "/)"
    if re.search(RegexPattern.hardcoded_array_brackets, argument): arg1, arg2 = "[", "]"

    simple_array = argument.replace(arg1, "")
    simple_array = simple_array.replace(arg2, "")
    clean_numbers = CallManager.find_call_arguments("(" + simple_array + ")")
    # Open the array
    ret_val = arg1
    for number in clean_numbers:
        # Cast all array numbers
        ret_val += "rpe_var( 52, " + number + " ), "
    # Remove last comma and closes array
    ret_val = ret_val[:-2] + arg2
    return ret_val


def replace_variable_exact_match(piece_to_replace, replacement, string):
    # Prepare the string for a regex, i.e escaping brackets or wildcards
    piece_to_replace = RegexPattern.escape_string(piece_to_replace)

    if not piece_to_replace.strip()[-1] == ".":
        piece_to_replace = piece_to_replace + r"(?!%val)"
        piece_to_replace = piece_to_replace + r"(?! *\()"
    # Before performing the substitution remove strings to avoid substitution inside them
    mask = BasicFunctions.literal_mask(string)
    literal_part = []
    n_of_literal = -1

    # Transforms the string in a list of char (strings are immutable and cannot be modified)
    string = list(itertools.chain.from_iterable([list(piece) for piece in list(string)]))
    for index, i in enumerate(mask):
        if i:
            # A new literal is beginning, add a list to store its value
            if index == 0 or not mask[index - 1]:
                n_of_literal += 1
                literal_part.append([])
            # The char is stored for late substitution
            literal_part[n_of_literal].append(string[index])
            # The char is overwrite with a placeholder
            string[index] = "#"

    # Reconvert the list to string and substitute the fix
    string = "".join(string)
    # Check the argument is passed with the same name as the keyword
    keyword = re.search(r'(%s\s*=\s*)%s' % (piece_to_replace, piece_to_replace), string, re.I)
    if keyword:
        string = list(itertools.chain.from_iterable([list(piece) for piece in list(string)]))
        # avoid casting the keyword
        len_keyword = len(keyword.group(1))
        n_of_literal += 1
        literal_part.append([])
        for i in range(keyword.start(), keyword.start() + len_keyword):
            literal_part[n_of_literal].append(string[i])
            string[i] = "#"

        string = "".join(string)

    string = re.sub(piece_to_replace, replacement, string)

    # Substitutes one at a time the placeholder for the char
    for index, substitution in enumerate(literal_part):
        string = re.sub("#+", "".join(literal_part[index]), string, 1)

    if not string.count(replacement):
        warnings.warn(" The requested substitution %s was not possible in string %s" % (replacement, string))

    return string


def find_call_in_original_file(subprogram, argument, argument_index, _file, target_type="dp", fix=False):
    """
        Open a file and look for a specific line that contains the subprogram and the arguments.
    """
    # TODO: Probably shouldn't use sp and wp since those are model specific.
    if target_type == "sp":
        target_type = "wp"
    # Add a cast to the proper type
    new_argument = "REAL(%s, %s)" % (argument, target_type)
    # Fix in case the argument already had a cast, in which case we'll only change the type of the cast
    if new_argument.count("REAL(REAL("):
        patt = "REAL\((.*),(.*)\)"
        m = re.search(patt, argument)
        new_argument = "REAL(%s, %s)" % (m.group(1), target_type)
    # Fix the pattern to account for regex rules
    pattern = r"\b%s\b####$$$$%s" % (subprogram, argument)
    pattern = pattern.replace("(", "\(")
    pattern = pattern.replace(")", "\)")
    pattern = pattern.replace("+", "\+")
    pattern = pattern.replace("*", "\*")
    pattern = pattern.replace("####", ".*")
    pattern = pattern.replace("$$$$", r"(\b|, *)")
    pattern += r"(\b|[, )])"

    # Initialize found to False
    found = False

    # Open file
    with open(_file, "r") as f:
        lines = [l for l in f]
        for line_index, line in enumerate(lines):
            if line.lower().count("subroutine") or line.lower().count("function"):
                continue

            # In case there's a call to the target routine with a line continuation, fix it and call again the function
            if line.lower().count(subprogram):
                # The line contains the subprogram name but the pattern doesn't match
                line = BasicFunctions.remove_comments(lines[line_index]).strip()
                # Check if it is a call with split args
                if line and line.strip()[-1] == "&":
                    line = BasicFunctions.merge_line_range(lines, line_index)
                    m = re.search(pattern, line, re.I)
                    if m:
                        # It merge the split call in one single line
                        BasicFunctions.merge_line_in_file(_file, line_index)
                        # Now the function can properly fix the call
                        return find_call_in_original_file(subprogram, argument, argument_index, _file, target_type, fix)
            else:
                continue

            # Look for the call to the routine with the proper arguments
            m = re.search(pattern, line, re.I)
            if m:
                calls = CallManager.call_to_subroutine(line)

                if len(calls) > 1:
                    print("Now what?")
                arguments = BasicFunctions.remove_keywords(CallManager.find_call_arguments(calls[0]))
                # Check if the argument is placed in the proper place
                try:
                    if arguments.index(argument) != argument_index:
                        continue
                except ValueError:
                    # It seems that this can happen if the exact same combination
                    # of routine argument has been fixed before.
                    continue
                found = True
                # TODO: Need to account for the possibility of having the same argument in different positions.
                new_line = replace_variable_exact_match(argument, new_argument, line)
                lines[line_index] = new_line + "\n"

    # In case we found the call overwrite the file with the fix
    # Otherwise return False
    if found:
        if fix:
            code = "".join(lines).strip()
            with open(_file, "w") as output:
                output.write(code)
        return True
    else:
        return False


def find_subprogram_lines(subprogram, module):
    indices = []
    # if module is None:
    #     module = subprogram.module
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
        raise Error.ProcedureNotFound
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
    return indices[0], indices[-1]


## PRIVATE

class Counter:
    def __init__(self):
        self.count = 0

    def up(self, how_much=1):
        self.count += how_much


def insert_variable_precision_to_main_variable(in_main, counter, vault):
    subroutine_calls = ""
    used_module = ""
    for module in vault.modules:
        module_variables = [v for v in in_main if v.module == module]
        # There are no rpe global variable in this module: skip
        if not module_variables:
            continue
        # Name of the subroutine must be different for each module
        subroutine_name = "assign_sbits_" + module.name
        subroutine_text = "\n    implicit none"
        for var in module_variables:
            # Assign the variable an id
            var.id = counter.count
            var.mutable = True
            counter.up()
            # Add the assignation in the subroutine call
            subroutine_text += insert_variable_precision_specification(var, "", apply_truncation=True)

        subroutine = "SUBROUTINE " + subroutine_name + "".join(subroutine_text) + "\nEND SUBROUTINE " + subroutine_name
        for line_index, line in enumerate(module.lines):
            # The first subroutine or function declaration has been found
            if re.search(RegexPattern.name_occurrence % "subroutine", line, re.I) or \
                    re.search(RegexPattern.name_occurrence % 'function', line, re.I):
                module.lines[line_index] = subroutine + "\n" + module.lines[line_index]
                break
        if line_index + 1 == len(module.lines):
            # The module just contains variables declaration, go back one line and insert befor the module ends
            insert_index = [i for i, l in enumerate(module.lines) if re.search(r'end\s+module\s+\w+', l, re.I)][0]
            module.lines[insert_index] = "CONTAINS\n" + subroutine + "\n" + module.lines[insert_index]

        # Add the function as public to the module
        contains_statement = [i for i, l in enumerate(module.lines) if l.lower().count("public")][0]
        module.lines[contains_statement] = "PUBLIC " + subroutine_name + "\n" + module.lines[contains_statement]
        module.rebuild_text()
        # Store all subroutine names that will be call in nemogcm
        subroutine_calls += "CALL " + subroutine_name + "\n"
        # Store modules names, they will be added to the use statement of nemogcm
        used_module += "USE "+ module.name + "\n"
    insert_module = [m for m in vault.modules if m.name == 'nemogcm'][0]
    line_index = [i for i, l in enumerate(insert_module.lines) if l.count("CALL mpp_init")][0]
    insert_module.lines[line_index] += "\n" + subroutine_calls
    # Find first use statement (no need to rebuild text, this is before all the calls)
    line_index = [i for i, l in enumerate(insert_module.lines) if l.count("USE ")][0]
    insert_module.lines[line_index] += "\n" + used_module
    insert_module.rebuild_text()


def insert_variable_precision_to_output_dummy(variable, counter_object, vault):
    import AutoRPE.UtilsRPE.ModifyCodeUtils as ModifyCodeUtils
    subprogram = variable.procedure
    module = subprogram.module

    # Find start and end of subprogram declaration
    indices = ModifyCodeUtils.find_subprogram_declarations_index(subprogram, module)
    first_use_line = indices[1]
    # The variable is not used in the subrou
    if not find_first_use_of_variable(variable):
        return
    if variable.is_optional:
        condition = "IF ( PRESENT(%s) )" % variable.name
    else:
        condition = ""

    if module:
        variable.id = counter_object.count
        variable.mutable = True
        counter_object.up()
        _line = module.lines[first_use_line]

        # member_name = None
        # if variable.is_member_of:
        #     member_name = BasicFunctions.remove_if_condition(_line).split(variable.name)[0] + variable.name
        module.lines[first_use_line] = insert_variable_precision_specification(variable, module.lines[first_use_line],
                                                                               condition,
                                                                               apply_truncation=True)
        module.rebuild_text()
        module.update_blocks(vault)
    else:
        warnings.warn("Variable %s not found %s in routine %s" % (
            variable.name, variable.procedure.module.name, variable.procedure.name))


def find_first_use_of_variable(variable):

    # Is it possible that var.module != subprogram.module?!
    subprogram = variable.procedure
    module = subprogram.module

    # Find start and end of subprogram declaration
    indices = find_subprogram_lines(subprogram, module)

    # Search for first use, avoiding subprogram declaration and end lines
    # We will need to add indices[0] - 1 to the line_index return value since that's our starting index
    for line_index, line in enumerate(module.lines[indices[0] + 1:indices[1]]):
        # Skip all declarations to avoids false positive that will block compilation.
        if line.count("::") or line.lower().count("implicit none") or line.find("use ") == 0:
            continue
        # Scroll subprogram's lines searching for the first use
        if re.search(RegexPattern.name_occurrence % variable.name, line, re.I):
            return True
    # The variable was not found in the subroutine
    return False


def find_first_use_of_member(variable, member):
    # Is it possible that var.module != subprogram.module?!
    subprogram = variable.procedure
    module = subprogram.module

    # pattern = '(^|\W+)%s(\W+|$)' % variable.name
    loop_level = 0
    loop_start = None
    where_level = 0
    where_statement_start = None

    # Find start and end of subprogram declaration
    indices = find_subprogram_lines(subprogram, module)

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
        elif re.search(r"^ *do *[\w]* *=", line, re.IGNORECASE):
            if loop_level == 0:
                loop_start = line_index
            loop_level += 1
        # Whenever a 'do loop' ends decrement nesting index
        # This way match bot the expression 'end do' and 'enddo' but excludes matches like 'enddo loop_name'
        elif re.search(r"^ *end\s*do", line, re.IGNORECASE):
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


def _check_if_condition(line, var_name):
    condition, line = BasicFunctions.split_if_condition(line)
    if condition:
        arg = CallManager.find_call_arguments(condition)
        for i_arg in arg:
            if re.search(r"\.NOT\.\s*PRESENT\s*\(\s*%s" % var_name, i_arg, re.I):
                return True
    if re.search(r'=\s*PRESENT\s*\(\s*%s\s*\)' % var_name, line, re.I):
        return True
    return False


def _in_which_type_definition(_line, type_def):
    _line = _line.strip().lower()
    _line = BasicFunctions.remove_literals(_line)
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
