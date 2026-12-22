import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.SourceManager as SourceManager

import re


def is_function_declaration_statement(line: str):
    """
    Checks if the line contains a function declaration statement.
    
    Parameters:
        line (str): A line of source code to check for a function declaration.

    Returns:
        bool: True if the line matches the syntax of a function declaration, False otherwise.
    """
    # Remove matches inside write(*,*) statements
    # Check for function declaration syntax
    is_start = re.search(RegexPattern.function_declaration, line, re.MULTILINE | re.IGNORECASE)
    if is_start:
        return True
    return False


def is_end_function_statement(line: str):
    """
    Checks if the line contains an 'end function' statement.
    
    Parameters:
        line (str): A line of source code to check for an 'end function' statement.

    Returns:
    -   bool: True if the line matches the syntax of an 'end function' statement, False otherwise.
    """
    is_end = re.match(RegexPattern.end_function_declaration, line, re.I)
    if is_end:
        return True
    return False


def is_a_number(string):
    """
    Checks if a string is a valid number and return its type if applicable.

    Parameters:
        string (str): The string to be checked.

    Returns:
        str or bool: The type of the number (e.g., 'integer' or 'real'), or False if it's not a number.
    
    Raises:
        ValueError: If the string cannot be converted to a number and does not match valid formats.
    """

    # Check if is just white spaces
    if not string.strip():
        return False
    else:
        string = string.lower().strip()

    # Remove unary operator if present
    string = BasicFunctions.remove_unary_operator(string)

    if has_intrinsics(string):
        return False

    match = re.match(RegexPattern.number_pattern, string, re.I)
    if match:
        value, exponent, specifier = match.groups()
        # If it has a kind specifier, check the lookup table
        if specifier:
            if specifier.isdigit() and value.isdigit() and exponent is None:
                return "integer"
            if specifier in VariablePrecision.lookup_table:
                return VariablePrecision.lookup_table[specifier]
            elif specifier in VariablePrecision.integer_kinds:
                return "integer"
            # elif specifier.isdigit():  # Check if it's a numeric kind specifier
            #     return "integer" if "." not in value and not exponent else lookup_table.get(specifier, False)
            return False  # Unknown kind specifier
        # If it has an exponent, it's a real number
        if exponent:
            if "d" in exponent:
                return VariablePrecision.real_id['dp']
            elif "e" in exponent:
                return VariablePrecision.real_id['wp']
        # If it has a decimal point, it's a real number
        if "." in value:
            return VariablePrecision.real_id['wp']
        # Otherwise, it's an integer
        return "integer"

    return False  # Not a valid number

def is_hardcoded_array(string, array=None):
    """
    Checks if the string represents a hardcoded array [form (/a, b/)] and optionally populate the
    array parameter.

    Parameters:
        string (str): The string to check if it represents a hardcoded array.
        array (list, optional): If provided, the array will be populated with the elements found in the array.

    Returns:
        bool: True if the string represents a hardcoded array, False otherwise.
    """
    import AutoRPE.UtilsRPE.CallManager as CallManager
    match = re.match(RegexPattern.hardcoded_array, string)
    if match:
        if array is not None:
            # remove_outer_brackets will remove parenthesis just if present
            content = "(" + BasicFunctions.remove_outer_brackets(match.group(2)) + ")"
            array.extend(CallManager.find_call_arguments(content))
        return True
    return False


def is_pointer_assignment(string: str):
    """
    Checks if the string represents a pointer assignment.

    Parameters:
        string (str): The string to check if it contains a pointer assignment.

    Returns:
        bool: True if the string represents a pointer assignment, False otherwise.
    """
    if re.search(RegexPattern.general_pointer_pattern, string, flags=re.I):
        return True
    return False


def is_logical_comparison(string: str):
    """
    Checks if the string contains a logical comparison operator.

    Parameters:
        string (str): The string to check for logical comparison operators.

    Returns:
        bool: True if the string contains a logical comparison operator, False otherwise.
    """
    for element in SourceManager.comparison_operators: 
        # To make sure it does not take pointer declarations (=>) as comparison operators:
        pattern_to_avoid = rf"^\s*\w+\s*=>.*"  # Pattern not to be matched
        if not re.search(pattern_to_avoid, string, re.I) and re.search(rf"{re.escape(element)}", string, re.I):
            return True
    return False


def is_keyword_argument(argument: str, key_arg=None):
    """
    Checks if the argument is a keyword argument and optionally store the key-value pair.

    Parameters:
        argument (str): The argument string to check.
        key_arg (list, optional): If provided, the list will be populated with the key and argument value.

    Returns:
        bool: True if the argument is a keyword argument, False otherwise.
    """
    if re.search(RegexPattern.key_word_argument, argument, re.I):
        if key_arg is not None:
            [key, argument] = argument.split("=", 1)
            key = key.strip()
            argument = argument.strip()
            key_arg.extend([key, argument])
        return True
    return False


def is_sliced(arguments: str|list[str]):
    """
    Checks if the contents contain slicing, meaning that the variable is an array.

    Parameters:
        arguments (str|list[str]): The arguments to check if they contain slicing.

    Returns:
        bool: True if any argument contains slicing, False otherwise.
    """
    if not isinstance(arguments, list):
        arguments = [arguments]
    if arguments:
        for arg in arguments:
            if re.match(r"\w*:\w*", arg) or arg == ":":
                return True
    return False


def is_string(arguments: str|list[str]):
    """
    Checks if any of the arguments provided contains a literal, meaning that the
    element should actually be a function call, not an array reference.

    Parameters:
        arguments (str|list[str]): The arguments to check if they contain a literal.

    Returns:
        bool: True if any argument is a literal, False otherwise.
    """
    if not isinstance(arguments, list):
        arguments = [arguments]
    if arguments:
        for arg in arguments:
            if arg.count("@"):
                return True
    return False


def is_array(contents: str):
    """
    Checks if the contents represent an array, optionally checking for slicing.

    Parameters:
        contents (str): The contents to check if they represent an array.
        check_sliced (bool, optional): If True, the function checks if the array is sliced.

    Returns:
        bool: True if the contents represent an array, False otherwise.
    """
    import AutoRPE.UtilsRPE.CallManager as CallManager
    # First does a first filter checking that the syntax is similar to a function call and afterwards
    # uses one of the two possible approaches, depending on having a vault available or not.

    # First we check if the contents match a function call syntax "name(<optional-args>)", since array references
    # and function calls have similar -or even exact, in some cases- syntax:
    m = re.match(RegexPattern.call_to_function, BasicFunctions.remove_spaces(contents), re.I)
    if not m:
        return False

    if contents == BasicFunctions.close_brackets(contents):
        # Find called function arguments or used array-indexes
        arguments = CallManager.find_call_arguments(contents)
        # If any of the arguments/indexes contains slicing, we now it's an array for certain
        if not is_string(arguments) and is_sliced(arguments):  # TODO: Is the first condition one necessary?
            return True
        # If any of the argument is a string (masked string, containing "@"), we know for certain it must be a function
        elif is_string(arguments):
            return False
        # Else, if argument is not None or [], it is ambiguous, since these two elements share syntax
        # Ex. my_func(a, b, c) or my_arr(i, j, k) -> no way of knowing without more context
        if arguments:  # Testing
            return "ambiguous"
    return False


def has_implied_loop(string: str, src=None):
    """
    Check whether an array constructor contains an implied loop.

    Parameters:
        string (str): Array constructor to analyse.
        src (list, optional): List in which to store the matched loop expression.

    Returns:
        bool: True if an implied loop is found, False otherwise.
    """
    match_ = re.search(RegexPattern.array_implied_loop, string, re.I)
    if match_:
        src.append(match_.group(1))
        return True
    return False


def has_operations(string: str, operand=None):
    """
    Checks if the string contains mathematical operations and optionally splits the operands.

    Parameters:
        string (str): The string to check for operations.
        operand (list, optional): If provided, the operands will be split and stored in the list.

    Returns:
        bool: True if the string contains mathematical operations, False otherwise.
    """
    operations = ["+", "-", "*", "/"]
    # Exclude key arguments
    if is_keyword_argument(string):
        return False
    # Check if string is just white spaces
    if not string.strip():
        return False

    if is_array(string):
        return False

    if operand is not None:
        # If we want to split the argument by operand, store the masked element in a dictionary
        dictionary_of_replacements = {}
        string = MaskCreator.mask_string_for_check_operation(string, dictionary_of_replacements)
    else:
        string = MaskCreator.mask_string_for_check_operation(string)

    # Now that all offenders have been masked, split the elements. We could do it directly with:
    # string = re.sub(r'(?<!/)[*/+\-](?!/)', '#', string), but then the operands array would not be used
    for op in operations:
        pattern_to_substitute = rf'(?<!/)[{re.escape(op)}](?!/)'
        # Substitute all operators with a placeholder
        string = re.sub(pattern_to_substitute, "#", string)

    # The string does not contains operations:
    if not string.count("#"):
        return False
    else:
        # Fill the passed vector
        if operand is not None:
            # Avoid unitary operators to be considered operators ( rn_Dt * (-10_wp)) => rn_Dt * -10_wp )
            string = re.sub(r"#\s*#", r"#", string)
            # Remove unary operators at the beginning of the string
            string = re.sub(r"^\s*#", "", string)
            # Split by placeholder
            arguments = string.split("#")
            # Strip from spaces due to substitutions
            arguments = [a.strip() for a in arguments]
            operand.extend(MaskCreator.unmask_from_dict(arguments, dictionary_of_replacements))
            # Substitute back all entities that were masked
        return True


def has_intrinsics(string: str):
    """
    Checks if the string contains any intrinsic function calls.

    Parameters:
        string (str): The string to check for intrinsic function calls.

    Returns:
        str or None: The name of the intrinsic function if found, None otherwise.
    """
    for key in SourceManager.list_of_key:
        if string.lower().count(key):
            key_match = r"\s*[ ,(+-]%s *= *\w" % key
            string = re.sub(key_match, "", string, re.I)

    # Split parenthesis opening
    if not string.count("("):
        return False

    possible_intrinsics = re.findall(r'\s*\b\w+\b\s*\(', string, re.I)

    for name in possible_intrinsics:
        # Remove last parenthesis and leading spaces
        name = name[:-1].strip()
        try:
            SourceManager.list_of_intrinsics[name.lower()]
            return name
        except KeyError:
            continue
    return None

def is_struct_element(contents: str) -> bool:
    """
    Checks if the contents represent a structure element (derived type).

    Parameters:
        contents (str): The contents to check for structure element notation (e.g., 'struct%element').

    Returns:
        bool: True if the contents represent a structure element, False otherwise.
    """
    if contents.count("%"):
        return True
    return False
    ...

def is_cast(contents: str, get_arguments: bool=False):
    """
    Checks whether a string is a variable that has a cast applied.

    Arguments:
        contents: the string to check whether is cast
        kind_specifier: if provided, it returns the kind of the real cast, if any
    """
    import AutoRPE.UtilsRPE.CallManager as CallManager
    cast_match = re.match(RegexPattern.real_cast, contents.strip(), re.I)
    if cast_match:
        if get_arguments:
            arguments = CallManager.find_call_arguments(contents.strip())
            # Return the kind-specifier if there is a match and get_kind_specifier = True
            return True, arguments
    # If kind_specifier is not provided, just return True/False and None, depending on match
        return True, None
    return False, None


def is_executable_statement(contents: str):
    """
    Checks whether the string is a type of fortran's executable statement (a function/subroutine call,
    assignation, a loop...). Declarations, interfaces... are part of the specification part, not executable,
    for example.

    Parameters:
        contents (str): Fortran source code statement to analyse.

    Returns:
        bool: True if identified as executable, False otherwise.
    
    Note:
        The classification is conservative and may return False for
        some executable statements to avoid misclassifying statement
        function declarations.
    """
    line = contents.strip().lower()
    executable = False

    # Not executable if its a function/interface/type/subroutine.. declarations
    if re.match(r"\bcall\s+\w+", line): executable = True     # True for subroutine calls
    elif re.search(r"\bprint\b", line) or re.search(r"\bread\b", line) or re.search(r"\bwrite\b", line): executable = True
    elif re.search(r"\bif\b", line): executable = True
    elif re.search(r"\bthen\b", line): executable = True
    elif re.search(r"\bselect\b", line): executable = True
    elif re.search(r"\bcase\b", line): executable = True
    elif re.search(r"\bwhere\b", line): executable = True
    elif re.search(r"\bdo\s+", line): executable = True
    elif re.search(r"\s*use\s+", line): executable = False
    elif re.search(r"=", line):
        if re.search(r"::", line): executable = False     # "=" means an assignation, but could also be parameter declaration
        elif re.match(r"^[a-z]\w*\s*\(\s*(?:[a-z]\w*(?:\s*,\s*[a-z]\w*)*)?\s*\)\s*=(?!=)", line):  #TODO update RegexPattern.statement_functions
            executable = False
        else:
            executable = True

    # Otherwise, we do not consider executable ( although in some cases it might be!
    # Better false negatives than false positives, as this condition is used to discard statement functions)
    return executable