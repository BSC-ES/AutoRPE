import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.Error as Error

import re


Fortran_builtins = ["dimension", "intent", "type",
                    "if", "elseif", "while",
                    "allocate", "deallocate",
                    "write", "read", "open", "inquire", "close",
                    "where", "case", "character", "format", "flush", "rewind"]


def is_function_declaration_statement(line):
    # Remove matches inside write(*,*) statements
    line = MaskCreator.remove_literals(line)
    # Check for function declaration syntax
    is_start = re.search(RegexPattern.function_declaration, line, re.MULTILINE | re.IGNORECASE)
    if is_start:
        return True
    return False


def is_end_function_statement(line):
    is_end = re.match(RegexPattern.end_function_declaration, line, re.I)
    if is_end:
        return True
    return False


def is_a_number(string):
    """Check if a string is a number and returns the type"""

    # Check if is just white spaces
    if not string.strip():
        return False
    else:
        string = string.lower().strip()

    # Remove unary operator if present
    string = BasicFunctions.remove_unary_operator(string)

    if has_intrinsics(string):
        return False

    # Checks for number in exponential notation
    exp = re.match(RegexPattern.number_exp_DPE_notation, string)
    # Checks for number with precision specified
    real_with_precision = re.match("^" + RegexPattern.real_number_with_precision + "$", string)
    if real_with_precision:
        # In case the number is a hardcoded real with a type specification,
        # check the lookup table to know to which type it corresponds and return it
        new_type = VariablePrecision.lookup_table[real_with_precision.group(2)]
        return new_type

    if exp:
        return VariablePrecision.real_id['wp']

    integer_with_precision = re.match(RegexPattern.integer_number_with_precision, string)
    if integer_with_precision:
        return "integer"
    # Check for pure integer and real numbers
    try:
        float(string)
        if string.isdigit():
            return "integer"
        else:
            return VariablePrecision.real_id['wp']
    except ValueError:
        return False


def is_an_hardcoded_array(string):
    match = re.match(RegexPattern.hardcoded_array, string)
    if match:
        return True
    return False


def is_pointer_assignment(string):
    pattern = ".* => .*"
    mask = MaskCreator.literal_mask(string)
    match = re.search(pattern, string, flags=re.I)
    if match and not mask[string.index("=>")]:
        return True
    return False


def is_logical_comparison(string):
    for element in SourceManager.comparison_operators:
        if string.lower().count(element):
            return True
    return False


def is_keyword_argument(argument):
    pattern = "^[^()'\"=]*=[^=]"
    if re.search(pattern, argument):
        return True
    else:
        return False


def is_array(contents, check_sliced=False):
    import AutoRPE.UtilsRPE.CallManager as CallManager
    """
        This function first does a first filter checking that the syntax is similar to a function call and afterwards
        uses one of the two possible approaches, depending on having a vault available or not.
    """
    # The syntax is be the same for vector and function (unless vector is sliced)
    m = re.match(RegexPattern.call_to_function, contents.strip(), re.I)
    if not m:
        return False

    if contents == BasicFunctions.close_brackets(contents):
        arguments = CallManager.find_call_arguments(contents)
        # No arguments: it is a function or a single variable
        if arguments:
            if not check_sliced:
                return True
            else:
                # check if an argument is a slice
                for arg in arguments:
                    if re.match(r"\w*:\w*", arg) or arg == ":":
                        return True
                return False
    return False


def has_operations(string):
    import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
    operations = ["+", "-", "*", "/"]
    # Exclude key arguments
    # TODO: Deal with "list comprehension" i.e. : ' (/ (zshift + REAL(ji,wp), ji = 1, jpi_crs*jpj_crs) /)'
    # TODO: This approach does not work

    if is_keyword_argument(string):
        return False
    # Check if string is just white spaces
    if not string.strip():
        return False
    else:
        string = string.lower().replace(" ", "")

    if string.count("'") or string.count('"'):
        return False

    if is_array(string):
        return False

    # Remove the unary operators
    string = BasicFunctions.remove_unary_operator(string)

    # Replace char that can cause false positive
    string = string.replace("=-", 'EQUAL_MIN')
    string = string.replace("(/", "BEGIN_VEC(")
    string = string.replace("/)", ")")

    # Substitutes arrays and structures, then deletes useless brackets
    string = MaskCreator.mask_arrays_and_structures(string)[1]

    # Check for exponential, regex is needed to ensure is not just one of the variables that ends with 'e'
    exp_DPE = re.search(RegexPattern.number_exp_DPE_notation, string)
    if exp_DPE:
        string = string.replace(exp_DPE.group(2), 'EXPONENTIAL_DPE')
    # The number to some power are not considered to have operation
    # exp_var = re.search(RegexPattern.number_exponentiation, string)
    # if exp_var:
    #     string = string.replace(exp_var.group(), 'EXPONENTIAL_VAR')

    for op in operations:
        if op in string:
            return True
    return False


def has_intrinsics(string):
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





# PRIVATE



