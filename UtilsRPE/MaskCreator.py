import re
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.Error as Error


def randStr(N):
    """Generates a random string with specified length"""
    import string
    import random
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choice(chars) for _ in range(N))


def literal_mask(string):
    split_string = [c for c in string]
    length = len(split_string)
    mask = []
    inside_literal = False
    marker = None
    for i in range(length):
        if split_string[i] == "\"":
            if not inside_literal:
                inside_literal = True
                marker = "\""
                mask.append(False)
            else:
                if marker == "\"":
                    inside_literal = False
                    marker = None
                    mask.append(False)
                elif marker == "'":
                    mask.append(True)
                else:
                    raise Error.ExceptionNotManaged("This should not happen!")
        elif split_string[i] == "'":
            if not inside_literal:
                inside_literal = True
                marker = "'"
                mask.append(False)
            else:
                if marker == "'":
                    inside_literal = False
                    marker = None
                    mask.append(False)
                elif marker == "\"":
                    mask.append(True)
                else:
                    raise Error.ExceptionNotManaged("This should not happen!")
        else:
            if not inside_literal:
                mask.append(False)
            else:
                mask.append(True)

    return mask


def remove_literals(string):
    mask = literal_mask(string)
    modified_string = "".join(
        [c if not mask[i] else " " for i, c in enumerate(string)])
    return modified_string


def mask_arrays_and_structures(string, only_array=False, only_structures=False):
    """ Replace all array and structures-like patter, creating a dictionary with the substitutions"""
    import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
    import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
    # Check if the entire string is an array
    if NatureDeterminer.is_array(string):
        return {"REPLACEMENT": string}, "REPLACEMENT"
    # Start masking
    start = True
    dictionary_of_replacements = {}
    array_replacement = {}
    # Checks for all array pattern, and substitute with random string of the same length
    while start:
        array_match = re.finditer(RegexPattern.array, string)
        start = [a.start() for a in array_match]
        for match_start in start[::-1]:
            array = BasicFunctions.close_brackets(string[match_start:])
            # Generate a placeholder with specified length
            dict_key = randStr(len(array))
            if not only_structures:
                dictionary_of_replacements[dict_key] = array
            array_replacement[dict_key] = array
            string = string[:match_start] + dict_key + string[match_start + len(array):]

        # Substitute structures with string
        if not only_array:
            struct_match = re.finditer(RegexPattern.structure, string)
            start_end = [[a.start(), a.end()] for a in struct_match]
            for match_start, match_end in start_end[::-1]:
                struct = string[match_start:match_end]
                dict_key = randStr(len(struct))
                dictionary_of_replacements[dict_key] = struct
                string = string[:match_start] + dict_key + string[match_start + len(struct):]
                # Cycle once more to check for arrays/functions after removing structures
                start = True
    if only_structures:
        string = unmask_from_dict(string, array_replacement)
    return dictionary_of_replacements, string


# def mask_structures(string):
#     string = mask_arrays_and_structures(string, only_structures=True)
#     array = re.findall(RegexPattern.array, string, re.I)
#     purged_string = string
#     if array:
#         array_store = []
#         for index, a in enumerate(array):
#             array_store.append(a)
#             # Substitute the array one at a time (same substitution in different places correspond to different index)
#             purged_string = purged_string[:purged_string.index(a)] + \
#                             "ARRAY" + str(index) + \
#                             purged_string[purged_string.index(a) + len(a):]
#     structure = re.findall(RegexPattern.structure, purged_string, re.I)
#     if structure:
#         for s in structure:
#             # Keep the length of the string constant, so that regex doesn't fail
#             substitution = ""
#             if s.count("ARRAY"):
#                 array_number = re.findall(r"\barray(\d+)", s, re.I)
#                 len_s = len(s)
#                 for number in array_number:
#                     len_s -= len("ARRAY" + number)
#                     substitution += "#" * len(array_store[int(number)])
#                 substitution += "#" * len_s
#             else:
#                 substitution = "#" * len(s)
#             # Don't replace with a word to avoid regex is_call_to_function to match
#             purged_string = purged_string.replace(s, substitution)
#         for index, a in enumerate(array):
#             # Simple replace will substitute array1 in array10, with a trailing 0
#             purged_string = re.sub(r"\bARRAY" + str(index) + r'\b', array_store[index], purged_string)
#         return purged_string
#     return string


def mask_intrinsics(string):
    import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
    import AutoRPE.UtilsRPE.CallManager as CallManager
    import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
    intrinsic = NatureDeterminer.has_intrinsics(string)

    while intrinsic:
        # Get the intrinsic call
        intrinsic_call = BasicFunctions.close_brackets(
            string[re.search(RegexPattern.name_occurrence % intrinsic, string, re.I).start():])
        called_arg = CallManager.find_call_arguments(intrinsic_call)
        arguments_to_remove = []
        if intrinsic.lower() == 'reshape':
            # Remove loop index if present
            called_arg = called_arg[:1]
        for arg in called_arg:
            if arg.split("=")[0] in SourceManager.list_of_key:
                arguments_to_remove.append(arg)
        # Removed key specification
        for arg in arguments_to_remove:
            called_arg.remove(arg)
        # Rejoin pure arguments
        if len(called_arg) > 1:
            string = string.replace(intrinsic_call, "(" + ",".join(called_arg) + ")", re.I)
        else:
            string = string.replace(intrinsic_call, called_arg[0], re.I)
        if BasicFunctions.is_all_inside_parenthesis(string):
            string = BasicFunctions.remove_outer_brackets(string)
        # Check for further intrinsics
        intrinsic = NatureDeterminer.has_intrinsics(string)
    # Check if is a cast with precision and the precision was not specified via key
    called_arg = CallManager.find_call_arguments("(" + string + ")")
    if len(called_arg) == 2:
        if called_arg[1] in VariablePrecision.lookup_table:
            return [called_arg[0]]
        # It is the dimension ?
        if NatureDeterminer.is_a_number(called_arg[1]):
            return [called_arg[0]]
    if len(called_arg) > 1:
        raise Error.VariableNotFound("The string %s is not a variable" % string)
    return called_arg


def unmask_from_dict(string, dictionary_of_replacements):
    if not (isinstance(string, list)):
        arguments = [string]
    else:
        arguments = string
    replacement = True
    while replacement:
        replacement = []
        for k in dictionary_of_replacements.keys():
            for a in arguments:
                if re.search(RegexPattern.name_occurrence % k, a):
                    replacement.append(a)
        for key, val in dictionary_of_replacements.items():
            for arg_index, arg in enumerate(arguments):
                if re.search(RegexPattern.name_occurrence % key, arg):
                    arguments[arg_index] = re.sub(RegexPattern.escape_string(key), val, arguments[arg_index])
    if not (isinstance(string, list)):
        return arguments[0]
    else:
        return arguments
