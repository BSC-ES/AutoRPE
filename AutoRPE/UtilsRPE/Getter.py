from typing import List, TYPE_CHECKING
import AutoRPE.UtilsRPE.Classes.Interface as Interface
from AutoRPE.UtilsRPE.Classes.Procedure import Procedure
from AutoRPE.UtilsRPE.Classes.CaseInsensitiveUtils import CaseInsensitiveList
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern

import re

# Add line to facilitate type checking without causing circular import
if TYPE_CHECKING:
    from AutoRPE.UtilsRPE.Classes.Vault import Vault


def get_variable(contents: str, procedure: Procedure=None, vault: 'Vault'=None, clean:bool =False):
    """
    Retrieves a variable based on its string representation, considering context.

    Parameters:
        contents (str): The string representation of the variable.
        procedure (Procedure, optional): The procedure context to search within.
        vault (Vault, optional): The vault containing metadata about the code.
        clean (bool): Whether to clean the string of operations and intrinsics.

    Returns:
        Variable: The variable object corresponding to the input string.

    Raises:
        VariableNotFound: If the variable is not found or the string does not represent a valid variable.
    """
    contents = contents.replace(" ", "").strip()

    contents = MaskCreator.remove_literals(contents)

    if clean:
        contents = BasicFunctions.remove_unary_operator(contents)
    if NatureDeterminer.has_intrinsics(contents):
        if clean:
            contents_no_intrinsic = MaskCreator.mask_intrinsics(contents)
            ret_val = []
            for c_no_i in contents_no_intrinsic:
                if not NatureDeterminer.is_a_number(c_no_i):
                    ret_val.append(get_variable(c_no_i, procedure, vault=vault))
            return ret_val
        else:
            raise Error.VariableNotFound("The string %s is not a variable" % contents)
    if NatureDeterminer.is_hardcoded_array(contents):
        raise Error.VariableNotFound("The string %s is not a variable" % contents)

    if NatureDeterminer.is_logical_comparison(contents):
        raise Error.VariableNotFound("The string %s is not a variable" % contents)

    split_elements = []
    if NatureDeterminer.has_operations(contents, split_elements):
        if clean:
            ret_val = []
            for el in split_elements:
                if not NatureDeterminer.is_a_number(el):
                    ret_val.append(get_variable(el, procedure, vault=vault))
            return ret_val
        else:
            raise Error.VariableNotFound("The string %s is not a variable" % contents)

    # Remove the indexing from array and DT:
    #   ght_abl <-- ght_abl(2:jpka)
    #   todelay%z1d <-- todelay(ji)%z1d(:)
    contents = BasicFunctions.remove_indexing(contents)

    if re.search(RegexPattern.variable, contents, re.I):
        try:
            return vault.get_variable_by_name(var_name=contents, procedure=procedure, check_associated_vars=True)
        except Error.VariableNotFound:
            raise Error.VariableNotFound

    if contents.count("%"):
        if contents.count("%val"):
            contents = contents.replace("%val", "")
            return get_variable(contents, procedure, vault)
        # Search for all others members
        try:
            return get_structure_member(contents, procedure, vault)
        except Error.MemberNotFound:
            raise Error.VariableNotFound

    if NatureDeterminer.is_keyword_argument(contents):
        # Removing before first =
        contents = contents[contents.find("=") + 1:].strip()
        return get_variable(contents, procedure, vault)

    raise Error.VariableNotFound("Variable %s: not found" % contents)


def get_pointer_assignment(line: str, vault: 'Vault', procedure: Procedure, var_type=VariablePrecision.real_id):
    """
    Finds pointer assignments in a line of code and retrieves the pointer variable and its target.

    Parameters:
        line (str): The line of code to analyze.
        vault (Vault): The vault containing metadata about the code.
        procedure (Procedure): The procedure context to search within.
        var_type (dict): A dictionary of valid types for the pointer.

    Returns:
        list[list]: A list containing the pointer and its target if found, or None.
    """

    if NatureDeterminer.is_pointer_assignment(line):
        ptr, target = _get_pointer_target(line, procedure, vault)
        if [ptr, target] != [None, None] and ptr.type in var_type:
            return [[ptr, target]]


def _get_pointer_target(line: str, procedure: Procedure, vault: 'Vault'):
    """
    Retrieve the pointer and its target from a Fortran pointer assignment.

    Handles pointers to variables and functions, including indexed
    pointers and assignments within conditional statements.

    Parameters:
        line (str): Line of Fortran code containing the pointer assignment.
        procedure (Procedure): Procedure context to search within.
        vault (Vault): Vault containing metadata about the source code.

    Returns:
        tuple or list: Pair containing the pointer and its target, which
            may be a variable or a function. Returns [None, None] if the
            target is NULL() or the procedure target cannot be resolved
            as a function.
    """
    # Ignore the if condition. This is not an ideal solution, but the easier for the moment
    line = BasicFunctions.remove_if_condition(line)
    if line.count("::"):
        line = line.split("::")[1]
    pointer, target = line.strip().split("=>")
    pointer = pointer.strip()
    target = target.strip()

    # Sometimes indexing uses SIZE intrinsic than makes it impossible to find the variable pt4d(1:SIZE(ptab, dim=1))
    if NatureDeterminer.has_intrinsics(pointer):
        pointer = MaskCreator.mask_intrinsics(pointer)[0]

    if target.lower().replace(" ", "") == "null()":
        return [None, None]
    else:
        ptr = get_variable(pointer, procedure, vault)
        # Is a pointer to procedure
        # TODO this try except is outdated
        if ptr.type == 'procedure':
            try:
                target = vault.get_block_by_name(target.strip(), procedure.module.name, 'Function')
                # It is a pointer to function, i.e. a variable is associated with it
                return ptr, target
            except Error.ProcedureNotFound:
                # It is a pointer to subroutine
                return [None, None]
        else:
            target = get_variable(target, procedure, vault)
    return ptr, target


def get_structure_member(contents: str, procedure: Procedure, vault: 'Vault'):
    """
    Retrieves the last member of a structure based on its string representation.

    Parameters:
        contents (str): The string representation of the structure.
        procedure (Procedure): The procedure context to search within.
        vault (Vault): The vault containing metadata about the code.

    Returns:
        Variable: The variable object corresponding to the last member of the structure.

    Raises:
        MemberNotFound: If the structure member is not found.
    """
    def loop_for_searching_member(split_contents, root_dt):
        # Iterate while it can be split by '%'
        while len(split_contents) > 1:
            # Check if it's a function call (procedure pointer)
            match = re.match(RegexPattern.call_to_function, BasicFunctions.remove_spaces(split_contents[1]))
            if match:
                member = match.group(1)
            else:
                split_contents = split_contents[1].split("%", 1)
                member = BasicFunctions.remove_indexing(split_contents[0])

            try:
                # Iterate the derived type variables and it's extension variables (type, extends(extended_t) :: my_t)
                search_array = root_dt.members + (root_dt.extension.members if root_dt.extension is not None else [])
                layer = [v for v in search_array if v.name.lower() == member.lower()][0]
            except IndexError:
                # We couldn't found the member
                raise Error.MemberNotFound

            # If type is procedure, we can return
            if layer.type == 'procedure':
                return layer

            try:
                # Search if the member is another dt #TODO: potential issues when only taking the first match
                root_dt = [dt for dt in vault.derived_types if dt.name.lower() == layer.type.lower()][0]
            except IndexError:
                # If split contents it's 1, it means that it's the final layer
                if len(split_contents) == 1 or layer.type == 'procedure':
                    return layer
                else:
                    raise Error.VariableNotFound("Variable %s not found", contents)
        return layer

    # The first part will be the root
    split_contents = contents.split("%", 1)

    # Find root variable
    root_variable = None
    try:
        root_variable = vault.get_variable_by_name(split_contents[0], procedure, check_associated_vars=True)
    except Error.VariableNotFound:
        # The root variable might be an associated variable to a different derived type
        if procedure.associated_elements and split_contents[0] in procedure.associated_elements:
            # TODO: should we search for the associated var or the whole thing? Ex. we have age%years, but at the
            # same time, age => person%age, so should we check person%age and then add years, or look directly for
            # person%age%years ??
            #whole_variable_name = f"{procedure.associated_elements[split_contents[0]]}%{"%".join(split_contents[1:])}"
            whole_variable_name = f"{procedure.associated_elements[split_contents[0]]}%{split_contents[1]}"
            split_contents = whole_variable_name.split("%", 1)
    # We check the new variable name
    if not root_variable:
        try:
            root_variable = vault.get_variable_by_name(split_contents[0], procedure)
        except Error.VariableNotFound:
            raise Error.VariableNotFound

    # Search for root derived type definition
    root_dt_list = [dt for dt in vault.derived_types if dt.name.lower() == root_variable.type.lower()]
    #root_dt = root_dt_list[0] if root_dt_list else None
    if len(root_dt_list) == 0:
        # TODO
        raise Error.DerivedTypeNotFound

    for root_dt in root_dt_list:
        # TODO: does this make sense? like what do we do if we find layers for more than one derived type?
        if root_dt.is_external:
            return None
        try:
            layer = loop_for_searching_member(split_contents, root_dt)
            return layer
        except Error.MemberNotFound or Error.VariableNotFound:
            continue

    raise Error.DerivedTypeNotFound
    #return layer


def get_type_of_contents(contents: str, procedure: Procedure, vault: 'Vault'):
    """
    Determines the type of a given string of code.

    Parameters:
        contents (str): The string representation of the code.
        procedure (Procedure): The procedure context to analyze.
        vault (Vault): The vault containing metadata about the code.

    Returns:
        str: The type of the contents.

    Raises:
        TypeOfContent: If the type of the contents cannot be determined.
    """
    contents = contents.replace(" ", "").strip()

    # Try to facilitate checks
    contents = BasicFunctions.remove_unary_operator(contents)

    if contents.find("rpe_var(") == 0:
        return "rpe_var"

    # Check if is a call to function, including intrinsic
    if CallManager.is_call_to_function(contents, procedure, vault):
        return get_function_type(contents, procedure, vault)

    if BasicFunctions.contain_literals(contents, procedure.module.dictionary_of_masked_string):
        return "char"

    if NatureDeterminer.is_logical_comparison(contents):
        return "logical"

    # Check if is an hardcoded array, and return the content type
    hardcoded_array = []
    if NatureDeterminer.is_hardcoded_array(contents, hardcoded_array):
        contents = hardcoded_array[0]
        return get_type_of_contents(contents, procedure, vault)

    # After checking it is not an array we remove parenthesis
    contents = BasicFunctions.remove_outer_brackets(contents)

    split_elements = []
    if NatureDeterminer.has_operations(contents, split_elements):
        types = []
        for element in split_elements:
            types.append(get_type_of_contents(element, procedure, vault))

        # Remove any possible None or external types
        types = {t for t in types if t not in (None, "external")}
        # Check if there are Undefined types
        types = {VariablePrecision.lookup_table[t.name] if isinstance(t, VariablePrecision.UndefinedPrecision) else t for t in types}
        if len(types) > 1:
            # Different types were used in the operation
            return BasicFunctions.combine_types(types)
        else:
            # Operands were all of the same type
            return types.pop()

    if NatureDeterminer.is_keyword_argument(contents):
        # Check if the keyword argument is of the type 'kind=<>'
        if re.search(r"^\s*kind\s*=\s*(\w+)", contents, re.I):
            specifier = re.search(r"^\s*kind\s*=\s*(\w+)", contents, re.I).group(1)
            if specifier not in CaseInsensitiveList(VariablePrecision.lookup_table.keys()+
                                                    list(VariablePrecision.integer_kinds)+
                                                    ["real", "integer", "complex", "char", "logical", "double precision"]):
                raise ValueError("Unknown kind specifier")
            else:
                return "kind_specifier"
        # Removing before first =
        contents = contents[contents.find("=") + 1:].strip()
        return get_type_of_contents(contents, procedure, vault)

    # Checks if it is a number
    num_type = NatureDeterminer.is_a_number(contents)
    if num_type:
        return num_type
    # # This function is vault agnostic, but the possibiliy of a function call
    # array = NatureDeterminer.is_an_array(contents)
    # if array:
    #     # Now the array will match with a simple variable
    #     contents = array

    # Remove the indexing from array and DT:
    #   ght_abl(2:jpka+b) --> ght_abl
    #   todelay(ji)%z1d(:) --> todelay%z1d
    clean_contents = BasicFunctions.remove_indexing(contents)

    # Remove exponentiation, so to identify variables :sla**(8.0_wp/3.0_wp) => sla
    clean_contents = MaskCreator.remove_pow(clean_contents)

    # Search if is a simple variable
    if re.search(RegexPattern.variable, clean_contents, re.I):
        try:
            # First check if its in associated variables:
            if clean_contents in procedure.associated_elements:
                return get_type_of_contents(procedure.associated_elements[clean_contents], procedure, vault)
            var = vault.get_variable_by_name(clean_contents, procedure, check_associated_vars=False)
        except Error.VariableNotFound:
            raise Error.VariableNotFound(f"Variable {clean_contents} couldn't be found in {procedure.name}.")
        # TODO: why was the try-except built like that? Shouldn't we first check all variables from the same module,
        # including the associated vars? We do this now:
        if var.module != procedure.module and clean_contents in procedure.associated_elements:
            original_contents = procedure.associated_elements[clean_contents]
            return get_type_of_contents(original_contents, procedure, vault)
        else:
            return var.type

    # Check if is a derived data type
    member = None
    if NatureDeterminer.is_struct_element(clean_contents):
        if clean_contents.split("%")[-1] == "val":
            return VariablePrecision.real_id['dp']
        try:
            member = get_structure_member(clean_contents, procedure, vault)
        except Error.VariableNotFound:
            # Check if root var of the structure is associated
            root_var_name = clean_contents.split("%")[0].strip()
            if procedure.associated_elements and root_var_name in procedure.associated_elements:
                return get_type_of_contents(procedure.associated_elements[root_var_name], procedure, vault)
        if member:
            # If it's a procedure we need to make it recursive to get the function type
            if member.type == 'procedure':
                try:
                    # First it's a string
                    contents = member.is_pointer + contents.split(member.name, 1)[1]
                except TypeError:
                    # Later is a list of procedures
                    contents = member.is_pointer[0].name + contents.split(member.name, 1)[1]
                # Make it recursive for pointers to procedures
                return get_type_of_contents(contents, procedure, vault)
            else:
                return member.type
        else:
            # Case of an external data type
            return None
    raise Error.TypeOfContent(f"Type of content for the argument {contents!r}: not found")


def get_intrinsic_type(function_call: str, procedure: Procedure, vault: 'Vault'):
    """
    Determines the type of an intrinsic function call.

    Parameters:
        function_call (str): The string representation of the intrinsic function call.
        procedure (Procedure): The procedure context to analyze.
        vault (Vault): The vault containing metadata about the code.

    Returns:
        str: The type of the intrinsic function call.

    Raises:
        ValueError: If the intrinsic function type is not defined in the metadata.
    """
    function_name = CallManager.find_called_function(function_call)
    try:
        intrinsic_type = SourceManager.list_of_intrinsics[function_name.lower()]
    except KeyError:
        return None
    if intrinsic_type == 'content_type':
        if function_name.lower() == 'real':
            return get_type_of_real_cast(function_call)
        return get_type_of_contents(CallManager.find_call_arguments(function_call)[0], procedure, vault)
    elif intrinsic_type == 'wp':
        return VariablePrecision.real_id['wp']
    elif intrinsic_type in [None, 'None']:
        raise ValueError("Please add the type specification for this intrinsic: %s" % function_name)
    else:
        return intrinsic_type


def get_function_type(function_call: str, procedure: Procedure, vault: 'Vault'):
    """
    Determines the return type of a function call.

    Parameters:
        function_call (str): The string representation of the function call.
        procedure (Procedure): The procedure context to analyze.
        vault (Vault): The vault containing metadata about the code.

    Returns:
        str: The return type of the function.
    """
    # Check if is an intrinsic
    intrinsic = NatureDeterminer.has_intrinsics(function_call)
    # Avoid to match with function  that has intrinsic as argument: iom_axis(size(rd3,3)) is NOT an intrinsic
    if intrinsic == CallManager.find_called_function(function_call):
        return get_intrinsic_type(function_call, procedure, vault)
    else:
        # Must be a function stored in vault
        function_name = CallManager.find_called_function(function_call)
        function = vault.get_subprogram_by_name(function_name, subprogram=procedure, block_type=['Function', 'Interface'])
        if isinstance(function, Interface.Interface):
            called_arguments = CallManager.find_call_arguments(function_call)
            function = get_interface(called_arguments, function, procedure, vault)
        return function.type


def get_dimension_of_contents(contents: str, block: Procedure, vault: 'Vault'):
    """
    Determines the dimensionality of a given variable or expression.

    Parameters:
        contents (str): The string representation of the variable or expression.
        block (Procedure): The procedure context to analyze.
        vault (Vault): The vault containing metadata about the code.

    Returns:
        int: The dimensionality of the contents.
    """
    # Matches arrays in the form of (/a,b,c/) or [a,b,c]
    if NatureDeterminer.is_hardcoded_array(contents):
        return 1
    # Remove outer brackets
    contents = BasicFunctions.remove_outer_brackets(contents)
    # Its a Char
    if BasicFunctions.contain_literals(contents, block.module.dictionary_of_masked_string):
        return 0
    # Its a Bool
    if contents.lower().count(".false.") or contents.lower().count(".true."):
        return 0

    if NatureDeterminer.is_keyword_argument(contents):
        # Split using only the  first equal
        _, argument = contents.split("=", 1)
        return get_dimension_of_contents(argument, block, vault)



    # Remove possible +/- before variables
    contents = BasicFunctions.remove_unary_operator(contents)

    # If a function is passed, check is an intrinsic
    if CallManager.is_call_to_function(contents, block, vault):
        fun = CallManager.find_called_function(contents)
        # These intrinsic ret val dimension, depends on the argument
        if fun.lower() in ["real", "rpe", "sqrt", "min", "max", "abs", "log", "aimag"]:
            return get_dimension_of_contents(CallManager.find_call_arguments(contents)[0], block, vault)
        # For these check if the dim keyword is passed
        elif fun.lower() in ['sum', 'maxval']:
            if contents.lower().count("dim="):
                dim = get_dimension_of_contents(CallManager.find_call_arguments(contents)[0], block, vault)
                if dim:
                    return dim - 1
                else:
                    return dim
            else:
                contents = CallManager.find_call_arguments(contents)[0]
        # COUNT returns a number
        elif fun.lower() in ["count", 'size']:
            return 0
        else:
            raise Error.ExceptionNotManaged("Something went wrong finding the dimension of %s" % contents)
    # Check if has operations
    split_elements = []
    if NatureDeterminer.has_operations(contents, split_elements):
        dimensions = [get_dimension_of_contents(el, block, vault) for el in split_elements]
        dimensions = [d for d in dimensions if d is not None]
        if not dimensions:
            dimensions = [0]
        return max(dimensions)
    # Simple number
    if NatureDeterminer.is_a_number(contents):
        return 0

    if NatureDeterminer.is_logical_comparison(contents):
        # Split the logical comparison and keep only the first element
        contents, _ = BasicFunctions.split_comparison(contents)
        return get_dimension_of_contents(contents=contents, block=block, vault=vault)

    # Must be a single variable
    var = get_variable(contents, procedure=block, vault=vault)

    # If is a sliced array, count how many slice are considered
    if contents.count(":"):
        if var.type == 'char':
            return var.dimension
        return contents.count(":")

    # If we have the var + index specification, like sdjf%fdta(2,2,1,2) or psgn(jf) then is a scalar
    if re.search(r"%s *\(.*\)" % var.name, contents):
        return 0
    return var.dimension


def get_interface(arguments: List[str], interface: Interface, block: Procedure, vault: 'Vault', uniform_intent=None):
    """
    Determines the specific interface subroutine that matches the given arguments.

    Parameters:
        arguments (list[str]): A list of arguments passed to the interface.
        interface (Interface): The interface object to search within.
        block (Procedure): The procedure context to analyze.
        vault (Vault): The vault containing metadata about the code.
        uniform_intent (str, optional): An intent to filter by (e.g., 'in', 'out').

    Returns:
        Subprogram: The subprogram within the interface that matches the arguments.

    Raises:
        InterfaceNotFound: If no matching routine is found.
    """
    # TODO: make sure this is what we are looking for
    optional_da = set()
    for indx, subprogram in enumerate(interface.subprogram):
        optional_da_for_subprogram = {da.name for da in subprogram.dummy_arguments if da.is_optional}
        if indx == 0:
            optional_da = optional_da_for_subprogram
        else:
            optional_da = optional_da.intersection(optional_da_for_subprogram)
    
    # Remove optional parameters specified by keyword
    keyword_arguments = [_x.split("=")[0].strip() if NatureDeterminer.is_keyword_argument(_x) else False for _x in
                         arguments]
    mandatory_arguments = []
    for index, kwa in enumerate(keyword_arguments):
        if kwa in optional_da:
            continue
        elif kwa in mandatory_arguments:
            new_index = [da.mandatory_position for da in interface.subprogram[0].mandatory_da if da.name == kwa][0]
            if len(mandatory_arguments) != new_index:
                raise Error.ExceptionNotManaged("The argument should be inserted in position new_index")
            else:
                mandatory_arguments.append(arguments[index])
        else:
            mandatory_arguments.append(arguments[index])
    argument_dimension = [get_dimension_of_contents(argument, block, vault) for argument in mandatory_arguments]
    argument_types = [get_type_of_contents(argument, block, vault) for argument in mandatory_arguments]

    return get_interface_from_mandatory_arguments(interface, argument_types, argument_dimension,
                                                  uniform_intent)


def get_interface_from_mandatory_arguments(interface: Interface, argument_types: List[str], argument_dimensions: List[int], uniform_intent):
    """
    Matches a specific subprogram in an interface based on mandatory arguments.

    Parameters:
        interface (Interface): The interface to analyze.
        argument_types (list[str]): The types of the mandatory arguments.
        argument_dimensions (list[int]): The dimensions of the mandatory arguments.
        uniform_intent (str, optional): An intent to filter by.

    Returns:
        Subprogram: The matching subprogram.

    Raises:
        InterfaceNotFound: If no matching subprogram is found.
    """
    # Sort the interface by number of mandatory arguments
    interface.subprogram.sort(key=lambda x: len(x.mandatory_da), reverse=True)
    # Search among those subroutines that have enough arguments to match
    subprogram = [s for s in interface.subprogram if len(argument_types) <= len(s.dummy_arguments)]
    for s in subprogram:
        len_arg = len(s.mandatory_da)
        # Exclude interface, that expects more arguments than the ones used
        if len_arg > len(argument_types):
            continue
        argument_intent = []
        if uniform_intent is not None:
            argument_intent = [da.intent for da in s.mandatory_da]
        # Some of the actual arguments, ca be optional not specified via keyword
        key = Interface.generate_dict_key(argument_types[:len_arg], argument_dimensions[:len_arg],
                                          argument_intent,
                                          uniform_intent)
        if uniform_intent is not None:
            if key in interface.agnostic_key[uniform_intent]:
                # Return the list of names
                key_list = interface.agnostic_key[uniform_intent][key]
                if len(key_list):
                    return interface[key_list[0]]
                else:
                    raise Error.InterfaceNotFound(
                        "More than a matching routine found for interface : %s" % interface.name)
        else:
            try:
                subprogram_name = interface.key[key]
            except KeyError:
                continue
            # Return corresponding subprogram
            return interface[subprogram_name]
    raise Error.InterfaceNotFound("No matching routine found for interface : %s" % interface.name)


def get_type_of_real_cast(string: str):
    """
    Determines the type of a real cast operation based on its arguments.

    Parameters:
        string (str): The string representation of the cast operation.

    Returns:
        str: The type of the real cast (e.g., 'sp', 'dp', etc.).
    """
    # Leave only the arguments
    arguments = CallManager.find_call_arguments(string)
    if len(arguments) == 1:
        return VariablePrecision.real_id['wp']
    elif len(arguments) == 2:
        _, arg_type = arguments
        # In case the type is specified along with keyword
        arg_type = re.sub(r'kind=', '', arg_type, flags=re.I)
        # TODO: Handling an edge case in NEMO 4.2.0 that was not present anymore in NEMO 4.2.2 or NEMO 5.
        # Must find a better solution but might be that is not necessary
        if arg_type == "2*wp":
            arg_type = "dp"
        elif re.match(r"\s*kind\s*\(([\w\.\_]+)\)", arg_type, re.I):
            kind_arg = re.match(r"\s*kind\s*\(([\w\.\_]+)\)", arg_type, re.I).group(1)
            if "_" in kind_arg:
                arg_type = kind_arg.split("_")[-1]
        return VariablePrecision.lookup_table[arg_type.lower()]


def get_individual_pointers(string: str, get_associated: bool=False):
    """
    Gets the individual pointer assignations when there are more than one in the same line.
    It can also be used for looking for associated variables if specified so.

    There are specific scenarios where we can have more than one "=>" in the same line: use
    only statements, associate statements containing more than one association, or function/
    subroutine calls where some of the arguments are pointers (ex. my_func(a=>aaa, b=>bbb)).
    However, in nemo/openIFS, we only have the first two cases

    Parameters:
        string (str): The string that contains the pointer assignations.
        get_associated (bool): Boolean to select if we also want associated variables or not.

    Returns:
        list[str]: List with each individual pointer assignation.
    """

    import re
    pattern = r':(?![^()]*\))|,(?![^()]*\))|::'

    if get_associated:
        # We need to get the associated variables, so we remove the ASSOCIATE keywords so we can split the string directly
        if re.search(r"^\s*associate", string, re.I):
            string = re.sub(r"(\bassociate\s*\(|\)$)", repl="", string=string, flags=re.I)
        # Check if there are more than one pointer/associated vars (with =>)

    if re.search(r"^\s*call\s+\w+\s*\(\s*(.*)\s*\)", string.strip(), re.I):
        string = re.search(r"\s*call\s+\w+\s*\(\s*(.*)\s*\)", string.strip(), re.I).group(1)
    # TODO: we could add the one for function calls with this syntax: "x = mytype(field1 => val1, field2 => val2)"
    if re.search(r"^\s*use\s+\w+\s*,\s*only\s*:\s*(.*)", string.strip(), re.I):
        # To get the renamed variables, we only need the part that comes after "only :":
        string = re.search(r"^\s*use\s+\w+\s*,\s*only\s*:\s*(.*)", string.strip(), re.I).group(1)

    if string.count("=>") <= 1:
        return [string.strip()]

    line_split = re.split(pattern, string)
    line_split = [element.strip() for element in line_split if "=>" in element]

    return line_split


def get_parent_procedure(procedure: Procedure):
    """
    It checks if 'procedure' is declared within another procedure, and if so,
    it returns the parent procedure. 

    Parameters:
        procedure (Procedure): child procedure.

    Returns:
        list[Procedure] : Parent procedure(s) of the procedure. It will contain more than one
                        item only if they are all nested.
    """

    # Main procedures dont have the start_end variable defined, because it takes the whole module,
    # so they don't have any parent procedure
    if procedure.start_end is None:
        return []
    # Start and end lines of the child subroutine:
    start_line, end_line = procedure.start_end

    # We check if any of the available subroutines can be its parent subroutine
    parent_procedures = []
    for subprogram in procedure.module.subprogram:
        if subprogram == procedure or subprogram.start_end is None: # TODO: fix this
            continue
        if subprogram.start_end[0] < start_line and subprogram.start_end[1] > end_line:
            parent_procedures.append(subprogram)

    parent_procedures.sort(key=lambda proc: proc.start_end[1])
    return parent_procedures