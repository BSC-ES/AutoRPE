from typing import List
from tqdm import tqdm
import AutoRPE.UtilsRPE.Classes.Variable as Variable
import AutoRPE.UtilsRPE.Classes.Module as Module
import AutoRPE.UtilsRPE.Classes.Subprogram as Subprogram
import AutoRPE.UtilsRPE.Classes.Interface as Interface
import AutoRPE.UtilsRPE.Classes.Procedure as Procedure
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.AttributeParser as AttributeParser
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.Error as Error
from AutoRPE.UtilsRPE.logger import clean_line, logger
from AutoRPE.UtilsRPE.Classes.CaseInsensitiveUtils import CaseInsensitiveDictionary
import re


def parse_sources(file_list: list, vault: 'Vault', extension: str):
    """
    Parses a list of source files and extracts relevant information into a vault structure.

    This function processes subprograms, variables, derived types, and more from the given source files.
    It identifies subroutines, functions, and module variables, then stores them in the vault.

    Parameters:
        file_list (list): List of source files to be parsed.
        vault (Vault): The database to store extracted information from the code.
        extension (str): The file extension to be used during parsing.

    Returns:
        Vault: The updated vault containing parsed information.
    """
    import functools
    import operator
    # Parsing subprograms and storing info in Module structures.
    print("\n")
    for file in tqdm(file_list, desc="Parsing subprograms and variables"):
        module = Module.Module(file, extension)
        find_subroutines(module, vault)
        find_functions(module, vault)
        find_module_variables(module)
        find_statement_functions(module, vault)
        vault.modules[module.name] = module
        # Add it after the main variables have been found, so as to add them to the variable dictionary as well
        vault.add_block(module.main)

    # Handle dependencies between subroutine and interfaced subroutine
    for subprogram_name in vault.block_dictionary["SubRoutine"]:
        if len(vault.block_dictionary["SubRoutine"][subprogram_name]) <= 1:
            continue
        actual_subprogram = next((sp for sp in vault.block_dictionary["SubRoutine"][subprogram_name] if not sp.interface_block),
                                    None)
        if not actual_subprogram:
            continue
        for subpr in vault.block_dictionary["SubRoutine"][subprogram_name]:
            if subpr.interface_block:
                subpr.interface_block = actual_subprogram

    # Update module.rpe_file attribue
    vault.update_files_from_blacklist()

    # Adding info on internal declaration of subroutines
    vault.add_scope_info()

    print("\nParsing Interfaces\n")
    # Parsing the interfaces and storing in Module.
    find_interfaces(vault)

    # Fill vault variable list, excluding interfaces which variables have already been added:
    block_list = vault.get_block_list(exclude_class=['Interface'])
    # Flatten the variable list before extending variables list
    vault.variables.extend(functools.reduce(operator.iconcat, [b.variables for b in block_list], []))

    print("Parsing derived types\n")
    # Parsing the derived types
    for module in vault.modules.values():
        find_types(module, vault)

    # # Trying to fix the types of real variables with custom types.
    # find_undefined_type_parameters(vault)

    # Fill blocks, and store used modules info
    for module in vault.modules.values():
        module.create_block(vault)
        # Find used module and store
        find_used_modules(module, vault)
    for module in vault.modules.values():
        module.add_use_only_variables(vault)

    # After having all the used parsed, propagate the inheritance, and add public var to available vars
    print("Add variables and subprograms accessible through use statement\n")
    vault.add_inheritance()

    add_module_subprogram(vault)

    # Add info when a Func or a Sbr is using a use statement
    vault.fill_sbp_variables_dict()

    fill_alloc_info(vault)
    # Store info of derived types in vault procedures
    for dt in vault.derived_types:
        for var in dt.members:
            vault.variables.append(var)

    # Trying to fix the types of real variables with custom types.
    find_undefined_type_parameters(vault)

    # Create an has table where variables identified by name + procedure + module
    vault.fill_hash_table()

    # Add to variables info about their belongings in namelist, to be used when inserting the %sbits info
    for module in vault.modules.values():
        find_namelist_variable(module, vault)

    # Now that vault.derived_types is full add extension to derived types if any
    vault.expand_derived_types()

    # Store the external used data types
    vault.store_external_data_structures()

    # Stores list of function/subroutines called on each lines, stores external procedures, add level info
    fill_line_info_call(vault)

    # Check that all external procedure are not just internal mispelled procedure
    check_external_function(vault)

    for list_of_call in vault.dictionary_of_calls.values():
        # Fill var info on used in external 
        if list_of_call[0].subprogram.is_external:
            for call in list_of_call:
                for arg in call.arguments:
                    variable = arg.variable
                    if variable is not None:
                        variable.is_used_in_external = call.name
        # Check if the call (any call from the list) corresponds to an interfaced subroutine, being called from
        # a non-rpe file. In this case, make the argument variables banned (cannot be changed)
        if any((not call.block.module.rpe_file) and call.subprogram.interface_block for call in list_of_call):
            # Modify argument variables from the interfaced block:
            for call in list_of_call:
                for var in call.subprogram.dummy_arguments:
                    var.is_banned = True
            # Modify argument variables of the actual subroutine
            if not call.subprogram.name.lower() in vault.modules.keys():
                continue
            subprogram = next((s for s in vault.modules[call.subprogram.name.lower()].subprogram if s.name.lower() == call.subprogram.name.lower()), None)
            if not subprogram:
                continue
            for var in subprogram.dummy_arguments:
                var.is_banned = True
                
    # Update working precisions list
    VariablePrecision.update_working_precisions()

    vault.procedures_dictionary = vault.block_dictionary['Procedure']
    # Passing to pointed objects the actual function/subroutine they points to
    process_pointers(vault)
    n_func = len(vault.block_dictionary['Function'])
    n_sbr = len(vault.block_dictionary['SubRoutine'].values())
    n_interfaces = len(vault.block_dictionary['Interface'].values())
    print("number of functions " + str(n_func) + "\n" +
          "number or subroutines " + str(n_sbr) + "\n" +
          "number or interfaces " + str(n_interfaces) + "\n" +
          "number or modules " + str(len(vault.modules)) + "\n" +
          "number of variables " + str(len(vault.variables)) + "\n" +
          "number or derived_types " + str(len(vault.derived_types)) + "\n")

    return vault


def add_module_subprogram(vault: 'Vault'):
    """
    Adds subprograms and associated information to each module in the vault.

    This function assigns subprograms (functions, subroutines, interfaces) to each module and
    stores information about accessible and indirectly accessible subprograms.

    Parameters:
        vault (Vault): The database containing modules and related information.
    """
    block_list = vault.get_block_list(only_class=['Function', 'SubRoutine', 'Interface'])
    for module in vault.modules.values():
        module.subprogram = [b for b in block_list if b.module == module]
        module.accessible_sbp = [b for b in block_list if b.module in module.accessible_mod]
        module.indirect_accessible_sbp = [b for b in block_list if b.module in module.indirect_accessible_mod]


def get_dummy_arguments(module: Module, index: int):
    """
    Retrieves the subroutine name and its dummy arguments from a specific line in the module.

    Given the line number in the module, this function extracts the subroutine name and any associated
    dummy arguments, handling special cases like function declarations with kind attributes.

    Parameters:
        module (Module): The module containing the source code.
        index (int): The line number to examine in the module.

    Returns:
        tuple: A tuple where the first element is the subroutine name (str) and the second element is
               a list of dummy arguments (list of str).
    """
    # Definition: Given a line number, returns the subroutine name and the dummy arguments (in case they exist)
    # Input: integer with line number
    # Output: tuple with routine name and list of dummy arguments
    line = module.lines[index]
    # Workaround to solve the problem that appears when there's a function declaration with (kind=...)
    if line.lower().count("function "):
        if line.find("(") < line.lower().find("function "):
            line = line[line.lower().find("function "):]

    # If the subroutine declaration does not have any parenthesis, this routine does not have any argument
    if not line.count("("):
        name = line.split()[1].strip()
        dummy_arguments = []
    # If otherwise it has dummy arguments, find them
    elif line.lower().count("result") or line.lower().count("bind("):
        name = line[:line.find("(")].split()[-1]
        dummy_arguments = []
        dummy_arguments += CallManager.find_call_arguments(BasicFunctions.close_brackets(line))
    else:
        name = line[:line.find("(")].split()[-1]
        dummy_arguments = CallManager.find_call_arguments(line)
    dummy_arguments = [x for x in dummy_arguments if x.strip()]
    return name, dummy_arguments


def find_subprogram_declaration(module: Module, _subprogram_start: int, _subprogram_end: int,
                                obj_to_find: str=r"^(?!USE\b)(.*)::(.*)"):
    """
    Finds and returns a list of variable declarations within a subprogram, given its start and end lines.

    Parameters:
        module (Module): The module containing the subprogram's source code.
        _subprogram_start (int): The starting line number of the subprogram.
        _subprogram_end (int): The ending line number of the subprogram.
        obj_to_find (Pattern): A regular expression pattern for identifying variable declarations..

    Returns:
        list: A list of strings containing variable declarations within the subprogram.
    """
    # Definition: Given the line numbers where a routine starts and ends,
    # return list of strings containing declarations
    # TODO: manage cases in which a routine contains other functions declarations.
    contains_index = [index
                    for index, line in enumerate(module.lines[_subprogram_start:_subprogram_end + 1])
                    if re.search(r'\s*\b%s\b' % 'contains', line, re.I)]
    
    if contains_index:
        _subprogram_end = _subprogram_start - 1 + contains_index[0]

    # Lines inside the routine
    _subprogram_lines = module.lines[_subprogram_start:_subprogram_end + 1]

    # Indexes of the lines containing the word 'interface'.
    interface_index = [index
                    for index, line in enumerate(_subprogram_lines)
                    if re.search(r'\s*\b%s\b' % 'interface', line, re.I)]
    
    new_subprogram_lines = []
    interface_index = [(interface_index[i],interface_index[i+1]) for i in range(0,len(interface_index),2)]

    for i in range(len(_subprogram_lines)):
        if not any([start <= i <= end for start, end in interface_index]):
            new_subprogram_lines.append(_subprogram_lines[i])

    # Lines that are variable declarations
    _all_declaration = [_l.strip() for _l in new_subprogram_lines if
                        re.search(obj_to_find, _l.strip(), re.I) and not
                        (re.search(RegexPattern.general_allocation, _l.strip(), re.I) or
                         re.search(RegexPattern.string_array_initialization, _l.strip(), re.I))]

    return _all_declaration


def add_struct_members(file: 'SourceFile', structure: Procedure.DerivedType):
    """
    Adds members of a structure to the main routine of the file. Given a structure, this method
    finds its members and adds them as variables to the 'main' routine of the provided file, if available.

    Parameters:
        file (File): The file object containing the structure and routines.
        structure (DerivedType): The structure object containing variables to be added to the main routine.

    Returns:
        None

    Raises:
        UnboundLocalError: If the 'main' routine is not found in the file.
    """
    # Definition: Given the routine name, the name of the dummy arguments and the lines containing declarations,
    # this method finds the attributes of each dummy arguments and adds all the information
    # into the object variable "routines".
    # Input:
    #       -routine_name: string with the routine name
    #       -dummy_arguments: list of strings with argument names
    #       -declarations: list of strings with variable declarations
    try:
        for obj in file.objects:
            if obj.name == "main":
                main = obj
                break
        for member in structure.variables:
            main.add_variable(member)

    except UnboundLocalError:
        print("Main not found for structure %s", structure.name)


def create_subprogram(module: Module, header: str, routine_name: str, dummy_arguments: list[str], var_declarations: list[str], used_modules: list[str],
                      subprogram_type: Subprogram):
    """
    Creates a subprogram (function or subroutine) with its associated variables and attributes.

    This function creates a subprogram object (function or subroutine) by processing its header, dummy arguments,
    variable declarations, and used modules. It determines the return value for functions and assigns appropriate
    attributes to the variables, including type, dimension, intent, and optional status.

    Parameters:
        module (Module): The module containing the subprogram.
        header (str): The header string of the subprogram.
        routine_name (str): The name of the subprogram.
        dummy_arguments (list): A list of dummy arguments for the subprogram.
        var_declarations (list): A list of variable declarations within the subprogram.
        used_modules (list): A list of modules used by the subprogram.
        subprogram_type (Subprogram): The type of the subprogram (Function or SubRoutine).

    Returns:
        Subprogram: The created subprogram object with associated variables and attributes.

    Raises:
        ValueError: If the subprogram type is not recognized (i.e., not a Function or SubRoutine).
    """
    if subprogram_type == Subprogram.Function:
        # Retrieve the ret_val name
        ret_type, ret_val = find_function_type_from_header(header, var_declarations)
        if not ret_val:
            ret_val = routine_name
    elif subprogram_type == Subprogram.SubRoutine:
        ret_val = None
    else:
        raise ValueError("Header does not correspond to function or routine")

    subprogram = subprogram_type(routine_name, module)

    if len(used_modules):
        subprogram.use_only_variables = [m.lower().split("use")[1].strip() for m in used_modules]
    # Reverse approach
    dummy_arguments = [x for x in dummy_arguments]
    # Create a lowercase set
    dummy_arguments_lowercase_set = {arg.lower() for arg in dummy_arguments}

    for declaration in var_declarations:
        m = re.search(RegexPattern.variable_declaration, declaration, re.I)
        # In this case it is not a variable declaration
        if re.search(r"^\s*contiguous\b", declaration, re.I):
            continue
        _attributes, variable = m.groups()
        # Check if it's an external function declaration (it has same syntax as a var declaration):
        external = re.search(RegexPattern.external_function_declaration, declaration, re.I)
        if external:
            # This is if we want to create a subprogram for the external function
            _type, _kind, _name = external.groups()
            external_function = Subprogram.Function(_name, module, True)
            external_function.type = _kind if _kind else _type
            # USE TYPES LISTS TO FIX TYPESSSS # TODO
            subprogram.declared_externals[_name] = external_function
            continue
        # Check if the dummy argument is inside the declaration arguments
        # If it is, take the type, dimension, intent and optional
        _var_type, _dimension, _intent, _optional, \
        _allocatable, is_pointer, is_parameter = AttributeParser.parse_attributes(_attributes, variable)

        variable_name = AttributeParser.get_variable_name(variable)

        _v = Variable.Variable(subprogram, variable_name, _var_type, _dimension, module, declaration)
        _v.is_allocatable = _allocatable
        _v.is_parameter = is_parameter

        # If the variable name is the same of the function or is return statement
        if ret_val is not None and _v.name.lower() == ret_val.lower():
            _v.is_retval = True
            subprogram.return_value = _v
            subprogram.type = _v.type
        _v.is_pointer = is_pointer
        
        # Check if the variable is a dummy argument in a case insensitive way.
        if variable_name.lower() in dummy_arguments_lowercase_set:
            _v.intent = _intent
            _v.is_optional = _optional
            _v.is_dummy_argument = True
            subprogram.dummy_arguments.append(_v)
        subprogram.add_variable(_v)

    # Save the position of the argument
    found_vars = [variable.name for variable in subprogram.variables]

    # Add position to dummy arguments
    for index, dummy_argument in enumerate(dummy_arguments):
        # Check that the dummy are all correctly spelled, otherwise match the proper variable in a case insensitive way.
        if dummy_argument not in found_vars:
            try:
                dummy_argument = handle_misspelled_variable(dummy_argument, found_vars)
            except Error.VariableNotFound:
                raise Error.VariableNotFound(f"The variable {dummy_argument} is misspelled in subprogram {routine_name} declaration in module {module.name} ")
        dummy_argument = subprogram.get_variable_by_name(dummy_argument)
        dummy_argument.position = index
        if not dummy_argument.is_optional:
            subprogram.mandatory_da.append(dummy_argument)
        for m_i, m_da in enumerate(subprogram.mandatory_da):
            m_da.mandatory_position = m_i
    # Order dummy_arguments by position
    subprogram.dummy_arguments.sort(key=lambda x: x.position)
    if subprogram_type == Subprogram.Function:
        # In case of function  declaration like INTEGER FUNCTION name() without return variable declaration
        if not [var for var in subprogram.variables if var.is_retval]:
            # Add the return value to functions variables
            _v = Variable.Variable(subprogram, ret_val, ret_type, 0, module)
            subprogram.add_variable(_v)
            _v.is_retval = True
            # Specify the type of the function
            subprogram.type = ret_type
            subprogram.return_value = _v
    # Save object
    return subprogram

def find_associated(module: Module, subprogram_start: int, subprogram_end: int):
    """
    Finds and returns a list of variables and subprograms that are only defined within the subprogram
    via the 'associate' statement.

    Parameters:
        module (Module): The module containing the source code to scan for subroutine declarations.
        subroutine_start (int): Index of the first line of the subprogram within the module.
        subroutine_end (int): Index of the last line of the subprogram within the module.

    Returns:
        CaseInsensitiveDictionary: case insensitive dictionary with the names of the new variables
                                   as keys and the original variables as values.
    """
    module_lines = module.lines[subprogram_start+1:subprogram_end] # without declaration and end declaration lines

    associated_elements = []
    in_block = 0
    for line in module_lines:
        # Scoping blocks do not need the "function/subroutine" keyword after end to work properly,
        # so we need to take those cases into account as well:
        if re.search(r"end\s+(subroutine|function)\b", line, re.I) or (in_block and re.match(r"\s*end\s*$",line,re.I)):
            in_block -= 1
        elif re.search(r"(subroutine|function)\s+\w+\s*\(*", line, re.I):
            in_block += 1            
        if in_block > 0:
            continue
        if re.search(r"\bassociate\s*\(", line, re.I):
            # There is an associate statement
            items_line = re.sub(r"\bassociate\s*\(\s*|\s*\)\s*$","", line, flags=re.I)
            current_elements = [item.strip() for item in re.split(r',(?![^\(]*\))', items_line)]
            associated_elements.extend(current_elements)
    for indx, element in enumerate(associated_elements):
        associated_elements[indx] = [elem.strip() for elem in element.split("=>")]

    # So far it looks like: associated_elements = [ ["pointer1", "target1"], ["pointer2", "target2"], ... ]
    # Now we make a dictionary out of it
    output_associated_elements = CaseInsensitiveDictionary()
    for item in associated_elements:
        if item[0] in output_associated_elements:
            # This happens in cases where there are subroutines declared within subroutines, and they both associate variables
            # with the same name.
            # Update1: Now "in_block" variable is used to avoid to store associated elements from
            # inner subprogram in the parent one.
            # Update2: This actually does happen, when in the source code a variables is associated twice (by mistake?). Now, we
            # will only raise this error if the Y part in X=>Y doesn't match the previously associated one.
            # TODO: check if this is correct
            if item[1] != output_associated_elements[item[0]]:
                raise NotImplementedError("This should not happen i think!")
        output_associated_elements[item[0]] = item[1]

    return output_associated_elements 

def find_subroutines(module: Module, vault: 'Vault'):
    """
    Finds subroutine declarations within a module, extracts their attributes, and stores them in the vault.

    This function scans the module's source code for subroutine declarations, identifies their names, dummy arguments,
    variable declarations, and used modules. It creates subroutine objects with appropriate attributes and adds them
    to the vault. It also identifies any internal subroutines declared within the subroutine's scope.

    Parameters:
        module (Module): The module containing the source code to scan for subroutine declarations.
        vault (Vault): The vault object where subroutines and their associated information are stored.

    Returns:
        None

    Raises:
        Error.SubprogramNotFound: If the corresponding `end subroutine` statement for a subroutine cannot be found.
    """
    #  Looks into the sourcefile for routine declarations, storing
    #  name, type, dimensions and optionality of the arguments.

    interface_block = False
    for _index, line in enumerate(module.lines):
        # Look if routine starts with (recursive) subroutine
        # TODO: make sure whether this kind of subroutines inside interface blocks should be stored as subroutines or
        # interfaces (they are part of explicit interface blocks). If they have to be interfaces and not subroutines,
        # just add `if interface_block: continue` after the if clause:
        if re.match(r"\s*interface\s*$", line, re.I):
            interface_block = True
        elif re.match(r"\s*end\s+interface\s*$", line, re.I):
            interface_block = False
        sbr_name = re.search(RegexPattern.subroutine_declaration, line, re.IGNORECASE)
        if sbr_name:
            sbr_name = sbr_name.group(1)
            subroutine_start = _index
            # Look for end subroutine statements
            try:
                subroutine_end = [index for index, l in enumerate(module.lines[subroutine_start:], start=subroutine_start)
                                  if re.search(r'end\s+subroutine\s+%s\b' % sbr_name, l, re.I)][0]
            except IndexError:    
                try:
                    message = f"The subprogram 'end subroutine {sbr_name}' statement from the module '{module.name}' doesn't have the subroutine name."
                    logger.warning(message)
                    # Trying to find the corresponding end_subroutine
                    try:
                        subroutine_end = [index + subroutine_start for index, l in enumerate(module.lines[subroutine_start:])
                                        if re.search(r'\bend\s+subroutine\s*$', l, re.I)][0]
                    except IndexError:
                        message = f"The subprogram 'end subroutine {sbr_name}' statement from the module '{module.name}' only contains an 'END' statement."
                        logger.warning(message)
                        subroutine_end = [index + subroutine_start for index, l in enumerate(module.lines[subroutine_start:])
                                                                if re.search(r'\bend\s*$', l, re.I)][0]
                except IndexError as err:
                    raise Error.SubprogramNotFound(
                        'The subprogram "end subroutine {subname}" statement from the module "{module}" has not been found.'.format(
                            subname=sbr_name, module=module.name))

            # Find name and dummy arguments
            subroutine_name, dummy_arguments = get_dummy_arguments(module, _index)
            # Find declarations
            var_declarations = find_subprogram_declaration(module, subroutine_start, subroutine_end,
                                                           obj_to_find=RegexPattern.variable_declaration)
            used_modules = find_subprogram_declaration(module, subroutine_start, subroutine_end,
                                                       obj_to_find=RegexPattern.use_statement)
            header = module.lines[subroutine_start]
            # Find associated variables within the subroutine
            associated_elements = find_associated(module, subroutine_start, subroutine_end)
            # Create subroutine objects, with variables and their attribute. Then add it to the module
            subroutine = create_subprogram(module, header, subroutine_name, dummy_arguments, var_declarations,
                                           used_modules, subprogram_type=Subprogram.SubRoutine)
            subroutine.interface_block = interface_block
            subroutine.start_end = (subroutine_start, subroutine_end)
            # Check if subroutines are defined inside this scope
            subroutine_lines = module.lines[subroutine_start + 1:subroutine_end - 1]
            subroutine.get_internal_subprograms(subroutine_lines)
            subroutine.associated_elements = associated_elements

            # Check if there are any enumerator declarations:
            enum_vars = []
            for _line in module.lines[subroutine_start:subroutine_end]:
                if re.search(RegexPattern.enumerator, _line, re.I):
                    enum_vars += _find_enumerator_variables(_line, module)
            subroutine.variables += enum_vars

            vault.add_block(subroutine)
            module.subprogram.append(subroutine)


def add_external_subprogram(unknown_calls: 'CallManager.SubprogramCall', vault: 'Vault'):
    """
    Adds external subprogram calls to the vault, marking variables used in external subprograms.

    This function stores external subprogram calls in the vault's block dictionary and marks variables used in
    these calls as involved in external subprograms.

    Parameters:
        unknown_calls (SubprogramCall): The object containing subprogram calls that are not yet recognized.
        vault (Vault): The vault object where subprogram call information and associated variables are stored.

    Returns:
        None
    """
    for subprogram_call in unknown_calls.args[0]:
        # Stores the external call in the database
        sbp_type = type(subprogram_call.subprogram).__name__
        vault.block_dictionary[sbp_type][subprogram_call.subprogram.name] = [subprogram_call.subprogram]
        for arg in subprogram_call.arguments:
            if arg.variable is not None:
                # When producing the final list of variable we will have to exclude these variables
                arg.variable.is_used_in_external = subprogram_call.name


def fill_line_info_call(vault: 'Vault'):
    """
    Populates the line information in the vault by processing function and subroutine calls in each module's line info.

    Iterates through each module and its line information, identifying function and subroutine calls. If a call
    corresponds to an unknown subprogram, it adds the external subprogram to the vault. The information is stored
    in the vault's dictionary of calls, with the key being the subprogram's name (or module name for non-external calls).

    Parameters:
        vault (Vault): The vault object containing the modules and their associated data.

    Returns:
        None
    """
    for module in tqdm(vault.modules.values(), desc="Fill info line module"):
        for line_info in module.line_info:
            # Remove if condition
            line = line_info.unconditional_line
            if_condition = line_info.if_condition
            block = line_info.block
            for line_part in line, if_condition:
                # Otherwise all function call ends up duplicated
                if not line_part.strip():
                    continue
                # Also continue if its an OpenMP directive
                if re.search(r"^\s*\!\$OMP", line_part, re.I):
                    continue
                # Search for functions
                try:
                    called_functions = CallManager.get_function(line_part, block, vault)
                except Error.MisclassifiedDerivedType:
                    # We were trying to classify a Derived Type constructor as a function call
                    continue
                except Error.ProcedureNotFound as unknown_subroutines_calls:
                    # If unknown function was found add it to vault
                    add_external_subprogram(unknown_subroutines_calls, vault)
                    called_functions = CallManager.get_function(line_part, block, vault)
                # Search for subroutines call ( after function, unknown function could be used as sbr argument)
                try:
                    called_subroutines = CallManager.get_subroutine(line_part, block, vault)
                except Error.ProcedureNotFound as unknown_subroutines_calls:
                    # If unknown subroutine was found add it to vault
                    add_external_subprogram(unknown_subroutines_calls, vault)
                    called_subroutines = CallManager.get_subroutine(line_part, block, vault)
                # Add the information to line info and fill vault dictionary of calls
                subprogram_call = called_functions + called_subroutines
                for i_s_call, s_call in enumerate(subprogram_call):
                    # Name will be subprogram name + module name, to avoid confusion among subprograms with same name
                    if not s_call.subprogram.is_external:
                        name = s_call.subprogram.module.name + "_mp_" + s_call.subprogram.name
                    else:
                        name = s_call.subprogram.name
                    s_call.line_info = line_info
                    # Store the index of the call wrt the total number of this function's call on the line
                    s_call.index = len([c for c in subprogram_call[:i_s_call] if c.name == s_call.name])
                    vault.dictionary_of_calls[name].append(s_call)

    print("\n")


def check_external_function(vault: 'Vault'):
    """
    Verifies that external subprograms are not mistakenly identified as internal due to misspelling,
    ensuring that variables used in external functions are properly analyzed.

    Parameters:
        vault (Vault): The vault object containing information about subprograms and interfaces.

    Returns:
        None
    """
    list_interface = [p[0].name.lower() for p in vault.block_dictionary['Interface'].values()]
    for procedure_type in ['SubRoutine', 'Function']:
        list_external = [p[0].name.lower() for p in vault.block_dictionary[procedure_type].values() if p[0].is_external]
        list_internal = [p[0].name.lower() for p in vault.block_dictionary[procedure_type].values()
                         if not p[0].is_external] + list_interface
        common = [le for le in list_external if le in list_internal]
        if common:
            message = f"{procedure_type} {common[0]} has been misspelled"
            clean_line()
            logger.warning(message)
            # raise Error.ExceptionNotManaged(message)

# def _fill_subprogram_level(vault):
#     # Recursive function to compute the level of the function in the pipeline
#     def compute_procedure_level(p, v):
#         # If the subprogram is not calling any function its level is 0
#         if not p.internal_call:
#             p.level = 0
#             return 0
#         # If there are internal calls, compute the pipeline level
#         set_depth = [-1]*len(p.internal_call)
#         for i, p_name in enumerate(p.internal_call):
#             internal_procedure = v.procedures_dictionary[p_name][0]
#             # The level of the internal call has already been computed
#             if internal_procedure.level != -1:
#                 set_depth[i] = internal_procedure.level
#             else:
#                 # We hit a recursive functions
#                 if p.name in internal_procedure.internal_call:
#                     internal_procedure.level = 1
#                 else:
#                     # Recursively compute the internal function level
#                     internal_procedure.level = compute_procedure_level(internal_procedure, v)
#                 set_depth[i] = internal_procedure.level
#         # Return the biggest among the level. the +1 accounts for this function extra-layer
#         return max(set_depth) + 1
#
#     # Store subprograms called by each subprogram
#     for call in vault.dictionary_of_calls.values():
#         # Using the dictionary of calls, we look where the call happened
#         for c in call:
#             # Retrieve the object describing the scope
#             scope = vault.procedures_dictionary[c.block.name]
#             # To avoid this we should store block name with subprogram_name_mp_module_name
#             if len(scope) != 1:
#                 Error.ExceptionNotManaged("One function expected, got two")
#             # Retrieve the actual name, in case it was a call to an interface
#             name = c.subprogram.name
#             # Check the call uses dummy arguments of real type (we do not care if the calls are not entangled)
#             used_da = [da for da in scope[0].dummy_arguments if da.type in VariablePrecision.real_id if
#                        da in [a.variable for a in c.arguments]]
#             if name not in scope[0].internal_call and used_da:
#                 scope[0].internal_call.extend([name])
#
#     # For each function in the dictionary, compute the "level" in the pipeline
#     for procedure_name in vault.procedures_dictionary:
#         if procedure_name == 'main':
#             continue
#         procedure = vault.procedures_dictionary[procedure_name][0]
#         if isinstance(procedure, Subprogram.SubRoutine) or isinstance(procedure, Subprogram.Function):
#             if procedure.level == -1:
#                 procedure.level = compute_procedure_level(procedure, vault)


def find_types(module: Module, vault: 'Vault'):
    """
    Scans the module for type declarations and extracts information about derived types and their members.

    This function looks for type declarations, including any type extensions, and parses the variables
    associated with each type. It then adds the derived types and their variables to the vault.

    Parameters:
        module (Module): The module containing lines of code to be analyzed for type declarations.
        vault (Vault): The database where derived types and their variables are stored.

    Returns:
        None
    """
    # Looks into the module lines for type declaration
    in_type_declaration = False
    derived_types = []
    type_name = None
    variable_counter = None
    for _index, line in enumerate(module.lines):
        # Look if routine starts with subroutine
        if not in_type_declaration:
            # Check if a type has been declared
            m = re.search(RegexPattern.type_declaration, line, re.I)
            if m:
                in_type_declaration = True
                variable_counter = 0
                type_name = m.group(3)
                extended_type = None
                # Case in which a type is extending another type, search the extended type name
                extend_statement = re.search(RegexPattern.name_occurrence % "extends", line, re.I)
                if extend_statement:
                    extend_statement = BasicFunctions.close_brackets(line[extend_statement.start():])
                    extended_type = CallManager.find_call_arguments(extend_statement)[0]
                # Create the structure
                derived_type = Procedure.DerivedType(type_name, module, extended_type)
                derived_types.append(derived_type)
        else:
            # Check if we are exiting a type declaration
            m = re.search(RegexPattern.end_type_statement, line, re.IGNORECASE)
            if m:
                in_type_declaration = False
            else:
                m = re.search(RegexPattern.variable_declaration, line, re.IGNORECASE)
                if m and not "allocate" in line.lower():
                    attributes, variables = m.groups()
                    var_type, dimension, intent, optional, \
                    allocatable, is_pointer, is_parameter = AttributeParser.parse_attributes(attributes, variables)

                    variable_name = AttributeParser.get_variable_name(variables)

                    v = Variable.Variable(derived_type, variable_name, var_type, dimension, module, _declaration=line)
                    if isinstance(v.type, VariablePrecision.UndefinedPrecision):
                        #VariablePrecision.add_real_precision(v.type.name, VariablePrecision.UndefinedPrecision)
                        VariablePrecision.add_real_precision(v.type.name, VariablePrecision.UndefinedPrecision(v.type.name))
                    v.position = variable_counter
                    v.is_dummy_argument = True
                    v.is_allocatable = allocatable
                    v.is_parameter = is_parameter
                    v.is_pointer = is_pointer
                    v.is_member_of = type_name
                    derived_type.add_member(v)
                    variable_counter += 1
    # Now that also the variables have been added to data structure we can fill the dictionary
    for dt in derived_types:
        vault.derived_types.append(dt)
        vault.add_block(dt)

def _find_enumerator_variables(line: str, module: Module):
    """
    It looks for the integer variables from the enumerator declaration line, creates those variables and
    returns them in a list.

    Parameters:
        line (str) : Enumerator declaration line.
        module (Module) : module where the declaration in done.

    Returns:
        list[Variable] : list with the variable objects.
    """
    vars = re.search(RegexPattern.enumerator, line, re.I).group(1).split(",")
    var_name_list = [re.sub(r"\s+|=\s*\w+", "", var) for var in vars]  # List of variable names
    output_var_list = []
    for var in var_name_list:
        # Now for each var name, we create a Variable and add them to module
        v = Variable.Variable(module.main, var, _type="integer", _dimension=0, _module=module, _declaration=line)
        output_var_list.append(v)
    return output_var_list

def find_statement_functions(module: Module, vault: 'Vault'):
    """
    Extracts statement function declarations from a module, including their names and arguments,
    and stores them in the vault.

    Parameters:
        module (Module): The module containing the function declarations.
        vault (Vault): The vault object where function metadata is stored.

    Returns:
        None
    """
    # TODO: Fix statement function detection in ImplementRPE tests when the statement
    # function appears immediately after the declarations. #The test-compatibility branch
    # will be merged with this limitation unresolved.

    # Statement functions must be declared in the specification part of a program/subprogram
    in_specification_part = True
    # Although in the same file, we can enter-leave the specification part everytime we enter
    # or leave a function/subroutine... So a way to keep track of that is to take into account
    # if we are inside a block, or inside a block inside another block... and so on:
    block_name = {0: "main"}
    in_block = 0

    # A statement function must:
    #   - be in the specification part (before 'contains', before any executable statement)
    #   - match a specific syntactic shape
    #   - name must not match a variable/function/subroutine... however, we cant tell apart
    #   variables/s.functions in declaration, so statement functions mus have been added as
    #   variables inside the module
    # 
    # A way to identify them, and properly classify them, can be finding all of them, then
    # matching them with "variables" already defined. These are not actually variables, but
    # at first we cannot tell them apart.
    for indx, line in enumerate(module.lines):
        # We use these conditions to make sure we are in the specification part of the code
        if re.search(r"end\s+interface\b", line, re.I):
            in_specification_part = True
            in_block -= 1
            continue
        elif re.search(r"^\s*interface\b", line, re.I):
            in_specification_part = True
            in_block += 1
            continue
        if NatureDeterminer.is_function_declaration_statement(line) or re.match(r"\s*subroutine\b", line, re.I):
            in_specification_part = True
            in_block += 1
            block_name[in_block] = re.search(r"\b(function|subroutine)\s+(\w+)", line, re.I).group(2)
            continue
        elif NatureDeterminer.is_end_function_statement(line) or re.match(r"\s*end\s+subroutine\b", line, re.I):
            if in_block == 0: in_specification_part = False
            in_block -= 1
            continue
        elif in_specification_part and NatureDeterminer.is_executable_statement(line):
            in_specification_part = False
            continue
        # If we are not in a specification part, we should not look for statement functions
        if not in_specification_part:
            continue

        # Match for this syntax: function_name (arg1, ... arg_i, ...) = expression
        st_function_match = re.search(RegexPattern.statement_function, line, re.I)
        if st_function_match:
            function_name, arguments, function_statement = st_function_match.groups()
            # We need to obtain individual arguments, not the whole thing:
            arguments = CallManager.find_call_arguments(arguments)  # Now we have a list of arguments
            # Check if these arguments appear in the function statement. If they don't, its not a statement
            # function. If they do, they could still be array indices so we cant know for sure.
            found_args = True
            for arg in arguments:
                if not re.search(rf"\b{arg}\b", function_statement, re.I):
                    found_args = False
                    break
            if not found_args:
                continue

            # Check if function name is among variables from the current block!
            function_variable = [var for var in module.variables if var.name == function_name]
            # If we are inside a block (subroutine, function...), we need to take into account variables from that scope
            if in_block:
                block = [subprogram for subprogram in module.subprogram if subprogram.name == block_name[in_block]][0]
                # TODO: Maybe consider all subprograms just in case we are in nested functions/subroutines ???
                function_variable += [var for var in block.variables if var.name == function_name]

            if not function_variable:
                print("Could not find declaration for this statement function")
            if len(function_variable) > 1:
                print("There should only be one i think!")  # TODO: it happens when the file contains a subroutine instead of a module

            # Statement functions are always scalar, so:
            if function_variable and function_variable[0].dimension > 0:
                continue

            # At this point, we should consider this a statement function, right?
            # We look for the dummy arguments first (declared in the scope of this block, not in the function itself)
            dummy_arguments = []
            same_da = {}
            for _indx, arg_name in enumerate(arguments):
                variable = [var for var in module.variables if var.name == arg_name]
                if in_block:
                    variable += [var for var in block.variables if var.name == arg_name]
                if not variable:
                    print("This should not happen no??")
                    raise Exception
                da = Variable.Variable(procedure=variable[0].procedure, _name=variable[0].name,
                                       _type = variable[0].type, _dimension = variable[0].dimension, 
                                       _declaration = variable[0].declaration, _module = variable[0].module)
                da.intent = "in"
                da.position = _indx
                da.name_as = [variable[0].hash_id]
                dummy_arguments.append(da)
                same_da[da] = variable[0]

            # Create function object, like a regular function
            function = Subprogram.Function(function_name, module)
            function.statement_function = True
            function.return_value = function_variable[0]
            function.type = function_variable[0].type
            for da in dummy_arguments: da.procedure = function
            function.dummy_arguments = dummy_arguments
            function.mandatory_da = dummy_arguments
            for da in same_da.keys():
                da.hash_id = BasicFunctions.hash_from_list([da.name, da.procedure.name, da.module.name])
                same_da[da].same_as.append(da.hash_id)
            function.start_end = (indx, indx)
            function.variables = dummy_arguments
            if in_block:
                function.scope = block
            else:
                function.scope = module.main
            # Modify the return variable so we know its part of a statement function
            for var in function_variable:
                var.is_retval = function
            # Save to module
            module.subprogram.append(function)
            # Save to Vault
            vault.add_block(function)

def find_module_variables(module: Module):
    """
    Extracts and processes variable declarations from a module, excluding variables within type and function
    declaration zones.

    Parameters:
        module (Module): The module to analyze for variable declarations.

    Returns:
        None
    """
    line_to_check = True
    in_module = True
    contains_line_index = -1

    for indx, line in enumerate(module.lines):
        if line_to_check:
            # TODO: If the file doesn't contain a module, but a standalone subroutine, function... the declared variables should not
            # be stored in this section:
            if indx == 0 and not re.match(r"\s*(module|program)\b", line, re.I):
                in_module = False
                line_to_check = False
                continue
            # Check if we are entering a type declaration zone
            is_type_declaration = re.search(RegexPattern.type_declaration, line, re.IGNORECASE)
            if is_type_declaration or NatureDeterminer.is_function_declaration_statement(line):
                line_to_check = False
                continue
        else:
            # Check if we are exiting a type declaration zone
            is_end_type_declaration = re.search(RegexPattern.end_type_statement, line, re.IGNORECASE)
            if in_module and (is_end_type_declaration or NatureDeterminer.is_end_function_statement(line)):
                line_to_check = True
            # TODO: It could be that the file contains a subroutine first and then a module ?????? this is just in case maybe it makes no sense
            elif re.match(r"\s*(module|program)\b", line, re.I):
                in_module = True
                line_to_check = True
            # Even if we are inside or exiting a type declaration zone, we have to jump to next line
            continue

        if line.strip().lower() == "contains":
            contains_line_index = indx
            break
        if re.match(r"\s*end\s+(program|module)\b", line, re.I):
            break
        # Look for variable declarations
        match = re.search(RegexPattern.variable_declaration, line, re.IGNORECASE)
        if match:
            attributes, variables = match.groups()
            var_type, dimension, intent, optional, \
            allocatable, is_pointer, is_parameter = AttributeParser.parse_attributes(attributes, variables)
            variable_name = AttributeParser.get_variable_name(variables)
            # It means is a variable and not a public subprogram
            if var_type:
                v = Variable.Variable(module.main, variable_name, var_type, dimension, module, _declaration=line)
                v.is_allocatable = allocatable
                v.is_pointer = is_pointer
                v.is_parameter = is_parameter
                v.is_kind_specifier = AttributeParser.is_kind_specifier(line)
                module.main.add_variable(v)
                module.main.add_accessible_var(v)
                module.variables.append(v)
                # Check if the variable is a precision specifier and if so, add it to the corresponding list
                selected_int_kind = re.search(r"(\w+)\b\s*=\s*selected_int_kind\s*\(", line, re.I)
                if selected_int_kind:
                    VariablePrecision.add_integer_specifier(selected_int_kind.group(1))
        # Look for vars within enumerators
        match = re.search(RegexPattern.enumerator, line, re.I)
        if match:
            enumerator_vars = _find_enumerator_variables(line, module)
            for v in enumerator_vars:
                module.main.add_variable(v)
                module.main.add_accessible_var(v)
                module.variables.append(v)
    # Check for associated variables within main
    associated_variables = find_associated(module, 0, contains_line_index)
    module.main.associated_elements = associated_variables
    # Check if its a precisions module
    if any(var.is_kind_specifier for var in module.main.variables):
        module.is_precision_module = True


def find_namelist_variable(module: Module, vault: 'Vault'):
    """
    Identifies variables in a namelist declaration, associates them with the module and namelist, and
    updates their metadata.

    Parameters:
        module (Module): The module containing the namelist declarations.
        vault (Vault): The database storing variables and their associated metadata.

    Returns:
        None
    """
    text = module.get_text().lower()
    if re.search(r"(\n*|^)[&0-9]*\s*\bnamelist\b", text, re.I):
        for index, line in enumerate(module.lines):
            if line.lower().strip().find("namelist") == 0:
                # Retrieve all variables in the namelist and set the module and name of the namelist
                namelist_variables = [var.strip() for var in line.split("/")[2].split(",")]
                namelist_name = re.search(r'namelist\s*/(.*)/', line, re.I).group(1)
                for nv in namelist_variables:
                    var = vault.get_variable_by_name(nv, module.line_info[index].block)
                    var.appears_in_namelist = [module.module_name, namelist_name]


def find_functions(module: Module, vault: 'Vault'):
    """
    Extracts function declarations from a module, including their names, arguments, and attributes, and stores
    them in the vault.

    Parameters:
        module (Module): The module containing the function declarations.
        vault (Vault): The vault object where function metadata is stored.

    Returns:
        None
    """
    # Definition: Looks into the sourcefile for routine declarations, storing the name, type,
    # dimensions and optionality of the arguments.
    interface_block = False
    for _index, line in enumerate(module.lines):
        if re.match(r"\s*interface\s*$", line, re.I):
            interface_block = True
        elif re.match(r"\s*end\s+interface\s*$", line, re.I):
            interface_block = False
        if NatureDeterminer.is_function_declaration_statement(line):
            function_start = _index
            # Look for end subroutine statements
            function_end = BasicFunctions.find_next_end(module.lines, _index, "end function")

            # Find name and dummy arguments
            function_name, dummy_arguments = get_dummy_arguments(module, _index)
            # Find declarations
            # TODO: what is the reason to use obj_to_find="::" and not the general variable declaration?
            variables_declarations = find_subprogram_declaration(module, function_start, function_end)
            used_modules = find_subprogram_declaration(module, function_start, function_end, obj_to_find=r"^use\s")
            # Find associated variables within the function
            associated_elements = find_associated(module, function_start, function_end)
            # Parse everything and store
            header = module.lines[function_start]
            function = create_subprogram(module, header, function_name, dummy_arguments, variables_declarations,
                                         used_modules, subprogram_type=Subprogram.Function)
            function.interface_block = interface_block
            function.start_end = (function_start, function_end)
            function_lines = module.lines[function_start + 1:function_end - 1]
            function.get_internal_subprograms(function_lines)
            function.associated_elements = associated_elements
            # Look for variables within enumerator blocks
            enum_vars = []
            for _line in module.lines[function_start:function_end]:
                if re.search(RegexPattern.enumerator, _line, re.I):
                    enum_vars += _find_enumerator_variables(_line, module)
            function.variables += enum_vars

            vault.add_block(function)
            module.subprogram.append(function)


def _create_interface(module: Module, interface_name: str, interfaced_procedure: list[str], vault: 'Vault',
                      is_abstract: bool, start_end=None):
    """
    Create an interface, associate its procedures and register it in the vault.

    Parameters:
        module (Module): Module containing the interface.
        interface_name (str): Name of the interface.
        interfaced_procedure (list[str]): Names of the associated procedures.
        vault (Vault): Vault containing the procedures and interfaces.
        is_abstract (bool): Whether the interface is abstract.
        start_end (list[int], optional): Start and end line indices of
            the interface. Defaults to None.
    """
    interface = Interface.Interface(interface_name, module, is_abstract)
    for ip in interfaced_procedure:
        interface.add_module_procedure(vault.get_subprogram_by_name(ip, interface, ['Function', 'SubRoutine']))
    interface.generate_key()
    interface.start_end = start_end
    # Don't add variables, since they have already been added from module procedures
    vault.add_block(interface, add_var=False)
    vault.interfaces_dictionary[interface.name] = interface


def find_interfaces(vault: 'Vault'):
    """
    Extracts interface declarations from all modules in the vault, identifies their associated procedures,
    and stores them as interface objects.

    Parameters:
        vault (Vault): The vault containing modules and their metadata.

    Returns:
        None
    """
    for module in vault.modules.values():
        # Definition: Looks into the sourcefile for interface declarations, storing the name.
        for _index, _line in enumerate(module.lines):
            interface_match = re.match(RegexPattern.interface_declaration, _line, re.I)
            if interface_match:
                declaration, interface_name, var = interface_match.groups()
                interface_start = _index
                interface_end = BasicFunctions.find_next_end(module.lines, _index, "end interface")
  
                if "abstract" in declaration.lower():
                    is_abstract = True
                elif interface_name is not None:
                    interface_name = interface_name.strip()
                    is_abstract = False
                else:
                    # interface to an external procedure or a procedure used in a procedure with the DEFERRED attribute
                    continue
                interfaced_procedure = []
                for interface_line in module.lines[interface_start:interface_end + 1]:
                    if re.search(r"^\s*(module\s+procedure)\b", interface_line, re.I):
                        match = re.search(r"^\s*(module\s+procedure)\b", interface_line, re.I).group()
                        line_procedure = re.sub(rf"({match}|::)\s*", "", interface_line, re.I)
                        line_procedure = [_r.strip() for _r in line_procedure.split(",")]
                        interfaced_procedure += line_procedure
                    if re.search(r"^\s*(procedure)\b", interface_line, re.I):
                        match = re.search(r"^\s*(procedure)\b", interface_line, re.I).group(1)
                        line_procedure = re.sub(rf"({match}|::)\s*", "", interface_line, re.I)
                        line_procedure = [_r.strip() for _r in line_procedure.split(",")]
                        interfaced_procedure += line_procedure
                    elif re.search(r"^\s*(subroutine|function)\b\s+(\w+)", interface_line, re.I):
                        subroutine_name = re.search(r"^\s*(subroutine|function)\b\s+(\w+)", interface_line, re.I).group(2)
                        interfaced_procedure += [subroutine_name]

                # Create a name for the abstract interface based on the procedures names
                if interface_name is None:
                    interface_name = "abstract_interface_" + "_".join(interfaced_procedure).replace(" ", "_")
                elif interface_name.lower() in ["assignation", "operator"]:
                    interface_name = f"{interface_name.lower()}_interface_"+"_".join(interfaced_procedure).replace(" ", "_")
                
                _create_interface(module, interface_name, interfaced_procedure, vault, is_abstract, (interface_start, interface_end))

            elif re.match(RegexPattern.generic_procedure, _line, re.I):
                # We handle declarations of generic procedures
                match = re.match(RegexPattern.generic_procedure, _line, re.I)
                interface_name = match.group(3)
                interfaced_procedure = [p.strip() for p in match.group(4).split(",")]
                _create_interface(module, interface_name, interfaced_procedure, vault, is_abstract=False)

    # Once the dictionary of interface is full, add the interface property "has mixed interface"
    for interface in vault.interfaces_dictionary.values():
        for subprograms in interface.agnostic_key['all'].values():
            # More than one subprogram correspond to the same agnostic key: is a sp/dp interface
            if len(subprograms) > 1:
                for s in subprograms:
                    s = interface.get_module_procedure(s)
                    s.has_mixed_interface = True


def find_used_modules(module: Module, vault: 'Vault'):
    """
    Parses the 'use' statements in a module to identify dependencies and imports variables or subprograms into the module.

    Parameters:
        module (Module): The module to analyze.
        vault (Vault): The vault containing all module definitions and metadata.

    Returns:
        None
    """
    for index, line in enumerate(module.lines):
        line = line.strip().lower()
        # First line will be the module name, skip it
        if re.match(r"\b(module|program)\s+", line, re.I):
            continue
        # No need to parse the entire file
        if not line.find("use ") == 0:
            break

        module_name = line.split()[1]

        use_only = []
        if line.count(","):
            use_only = line.split(":")[1].lower().replace("only", "")
            use_only = use_only.lower().replace(":", "").strip()
            use_only = [u.strip() for u in use_only.split(",")]
        if module_name.count(","):
            # Remove the "only" information
            module_name = module_name.split(",")[0].strip()

        # Add to the module the used modules
        try:
            used_module = vault.modules[module_name]
        except KeyError:
            # It was an external import
            continue

        # Sometimes use statement are repeated
        if used_module not in module.accessible_mod:
            if use_only:
                for var in use_only:
                    # New way of adding use-only vars. Since we do this for modules one by one, we
                    # might be trying to add a "use-only" var before the actual variable was stored.
                    # We could do it in a recursive way, but we added a new function after all variables
                    # were stored, so for now we only store names, not Variable objects:
                    module.use_only.append((var, module_name))
                    # TODO: in cases where we have "dp => jprb", for example, we need to find
                    # a way to keep track of the associated variables, so maybe we should actually
                    # split them and store them in the "add_use_only_variables" function, not here.
                    continue
                    # try:
                    #     var = vault.modules[module_name].get_variable(var, 'main')
                    # except Error.VariableNotFound:
                    #     # It means a subprogram has been imported
                    #     continue
                    # module.use_only.append(var)
            else:
                module.accessible_mod.append(used_module)


def fill_alloc_info(vault: 'Vault'):
    """
    Identifies allocation and deallocation of allocatable variables and updates their metadata.

    Parameters:
        vault (Vault): The vault containing all modules, variables, and metadata.

    Returns:
        list: A list of allocatable variables with their type, dimensions, name, allocation block, and module.
    """

    def find_mem_statement(var, l_i, pattern):
        # Remove conditional part, where variables can't be allocated
        line = l_i.unconditional_line
        if re.search(pattern % var.name, line, re.I):
            # Check that we did not match a member with the same name: a_i will also match %a_i
            if not re.search(RegexPattern.allocation_member_name % var.name, line.replace(" ", ""), re.I):
                return True
        return False

    alloc_list = [v for v in vault.variables if v.is_allocatable]
    for alloc_var in alloc_list:
        f_a = False
        f_da = False
        if alloc_var.is_global:
            line_info = []
            for m in [alloc_var.module] + alloc_var.procedure.module.used_by:
                line_info.extend(m.line_info)
            # Variables can be allocated just inside subprograms
            line_info = [li for li in line_info if li.block.name == 'main']
        else:
            module = alloc_var.module
            procedure = alloc_var.procedure.name
            line_info = [li for li in module.line_info if li.block.name == procedure]

        # Search in all possible lines
        for l_info in line_info:
            if not f_a:
                if find_mem_statement(alloc_var, l_info, pattern=RegexPattern.allocation_variable_name):
                    f_a = True
                    alloc_var.allocate_info.line_info = l_info
            if not f_da:
                if find_mem_statement(alloc_var, l_info, pattern=RegexPattern.deallocation_variable_name):
                    f_da = True
                    alloc_var.allocate_info.is_deallocated = True
            if f_a and f_da:
                break
    return [[v.type, v.dimension, v.name, v.allocate_info.line_info.block.name, v.module.name] for v in vault.variables
            if
            v.is_allocatable and v.allocate_info.line_info is not None and not v.allocate_info.is_deallocated]


def find_function_type_from_header(header: str, var_declaration: list[str]):
    """
    Extracts the return type and name of a function from its header and variable declarations.

    Parameters:
        header (str): The function declaration line.
        var_declaration (list): A list of variable declarations within the function.

    Returns:
        tuple: A pair containing the function's return type and name.
    """

    def extract_function_name(header):
        match = re.search(r'\bFUNCTION\s+(\w+)', header, re.IGNORECASE)
        return match.group(1).lower() if match else None
    
    def extract_result(header, fun_name):
    # Look for the result clause with a simple regex
        match = re.search(r'\bresult\s*\(\s*(\w+)\s*\)', header, re.IGNORECASE)
        if match:
            return match.group(1).lower()
        else:
            return fun_name.lower()

    # Get the function name
    fun_name = extract_function_name(header)

    # Check if a return val is declared
    ret_val = extract_result(header, fun_name)

    # Check if the return_val typ is specified among the function variables
    declaration_of_retval = [v.split("::")[1].lower().strip() for v in var_declaration
                             if v.split("::")[1].lower().strip() in [fun_name, ret_val]]
    if declaration_of_retval:
        return None, declaration_of_retval[0]
    # The type is specified in front of the function
    pattern = r"(.*)\s*\bfunction\s+"
    match = re.search(pattern, header.strip(), re.IGNORECASE)
    fun_type = remove_brackets_content(match.groups(0)[0].strip().lower())
    if fun_type == "real":
        real_declaration = match.group(1)
        nt = re.match(RegexPattern.precision_of_real_declaration, real_declaration, re.I)
        if nt is not None:
            if nt.group(3) not in VariablePrecision.lookup_table:
                VariablePrecision.lookup_table[nt.group(3)] = VariablePrecision.UndefinedPrecision(nt.group(3))
            fun_type = nt.group(3)
        else:
            print("Type specifier not found in real function " + header + " declaration")
            return VariablePrecision.real_id['wp']
    if match.group(0).count('rpe_var'):
        return 'rpe_var', fun_name
    else:
        return fun_type, fun_name


def remove_brackets_content(string: str):
    """
    Removes the content inside parentheses, including the parentheses themselves.

    Parameters:
        string (str): The input string.

    Returns:
        str: The string with parentheses and their content removed.
    """
    op = [i for i, x in enumerate(string) if x == "("]
    cp = [i for i, x in enumerate(string) if x == ")"]
    _new_line = []
    for n in range(len(string)):
        # If comma index n is outside parenthesis (number of openings equal number of closings) substitute
        if len([x for x in op if x <= n]) == len([x for x in cp if x < n]):
            _new_line += [string[n]]
    return "".join(_new_line)


def process_pointers(vault: 'Vault'):
    """
    Processes pointer variables in the vault, resolving their types and ensuring there are no duplicates.

    Parameters:
        vault (Vault): The vault containing the variables and types to process.

    Returns:
        None
    """
    for var in vault.variables:
        if var.is_pointer:
            if var.is_pointer.count("type"):
                pointer_name = var.is_pointer.replace("type", "")
                pointer_name = BasicFunctions.remove_outer_brackets(pointer_name)
                search_array = vault.derived_types
            elif var.is_pointer.count("class"):
                # Same of type, but for compiler reason they have to be declared as classes
                pointer_name = var.is_pointer.replace("class", "")
                pointer_name = BasicFunctions.remove_outer_brackets(pointer_name)
                search_array = vault.derived_types
            elif var.type == "procedure":
                pointer_name = var.is_pointer
                search_array = []
                for val in vault.procedures_dictionary.values():
                    search_array += val
            else:
                # It is a pointer to real or a pointer to integer
                continue
            pointed_obj = [obj for obj in search_array if obj.name == pointer_name]
            if len(pointed_obj) > 1:
                raise Error.DuplicatedObject
            else:
                var.is_pointer = pointed_obj
            continue


def handle_misspelled_variable(dummy_argument: str, variables: List[str]):
    """
    Checks if a dummy argument is in the variables list, case insensitively.

    Parameters:
        dummy_argument (str): The dummy argument to check.
        variables (List[str]): The list of variables to search.

    Returns:
        str: The matching variable if found.

    Raises:
        Error.VariableNotFound: If no matching variable is found.
    """
    for variable in variables:
        if dummy_argument.lower() == variable.lower():
            return variable
    raise Error.VariableNotFound(f"The variable {dummy_argument} is misspelled.")



def find_undefined_type_parameters(vault: 'Vault'):
    """
    Finds and assigns types to undefined kind parameters used in the code, based on the declaration.

    Parameters:
        vault: The vault containing variables and their metadata.

    Returns:
        None

    Raises:
        NotImplementedError: If multiple potential types are found for the same kind parameter.
    """

    import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
    lookup_table = VariablePrecision.lookup_table
    variables = vault.variables
    functions = vault.block_dictionary["Function"]
    for key, value in lookup_table.items():
        if isinstance(value, VariablePrecision.UndefinedPrecision):
            potential_candidates = [v for v in variables if v.name.upper() == value.name.upper()]
            potential_types = {get_type_from_declaration(v.declaration) for v in potential_candidates if v.declaration}
            if len(potential_types) == 1:
                new_type = next(iter(potential_types))
                VariablePrecision.add_real_precision(key, new_type)
                for variable in variables:
                    if isinstance(variable.type, VariablePrecision.UndefinedPrecision):
                        if variable.type.name == value.name:
                            variable.type = new_type
                for function_name, function_list in functions.items():
                    for function in function_list:
                        if isinstance(function.type, VariablePrecision.UndefinedPrecision):
                            if function.type.name == value.name:
                                function.type = new_type
            elif not potential_types:
                # There might be real types of C (TODO: find way of handling these)
                if "c_" in key.lower():
                    continue
            else:
                raise NotImplementedError("More than one potential type found? Please report since it neved happened with our tested codes.")


def get_type_from_declaration(declaration: str) -> str:
    """
    Extracts and deduces the type from a variable declaration.

    Parameters:
        declaration (str): The variable declaration, e.g., 'real :: var = kind_parameter'

    Returns:
        str: The deduced type based on the declaration.
    """
    type_definition = declaration.split("=")[-1].strip()
    return deduce_precision(type_definition)


def deduce_precision(fortran_kind: str) -> str:
    """
    Determines if the Fortran kind specifier corresponds to single or double precision.
    
    Parameters:
        fortran_kind (str): The Fortran kind specification as a string (e.g., 'kind ( 1.0D+00 )').
    
    Returns:
        str: 'single' if the specifier corresponds to single precision,
             'double' if it corresponds to double precision.
    
    Raises:
        ValueError: If the input string does not contain a valid precision specifier.
    """
    # TODO: does it make sense?
    # Precision table
    def get_precision(a):
        table = {(0,5): "hp", (6,10): "sp", (11,17): "dp", (30,33): "ep"}
        for (low, high), precision in table.items():
            if low <= int(a) <= high:
                return precision
    
    def is_number(value: str):
        try:
            float(value)
            return True
        except:
            return False

    # Normalize and extract the kind argument
    fortran_kind = fortran_kind.strip().lower()
    if fortran_kind in VariablePrecision.lookup_table:
        return VariablePrecision.lookup_table[fortran_kind]

    if "selected" in fortran_kind:
        # we need to focus on the values
        _type, _precision = re.search(r"selected_(real|int)_kind\s*\(([0-9\s]+,[0-9\s]+|[0-9\s]+)\)(?=\s*!|$)", fortran_kind).groups()
        if _type == "real":
            a, b = _precision.split(",")
            return get_precision(a)
        elif _type == "int":
            return "integer"

    elif "kind" in fortran_kind and "(" in fortran_kind and ")" in fortran_kind:
        # Extract the value inside the parentheses
        precision_value = fortran_kind.split("kind")[1].strip(" ()")
        
        # Check for 'd' indicating double precision
        if "d" in precision_value:
            return "dp"
        # Check for 'e' indicating single precision
        elif "e" in precision_value or is_number(precision_value):
            return "sp"
        else:
            raise ValueError(f"Unrecognized kind specifier: {fortran_kind}")
    else:
        raise ValueError(f"Invalid Fortran kind string: {fortran_kind}")
