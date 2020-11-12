from AutoRPE.UtilsRPE.CurrentBlock import CurrentBlock
from AutoRPE.UtilsRPE.Functions import close_brackets,\
    literal_mask, \
    type_of_contents, \
    find_call_arguments, find_argument_intervals, is_call_to_function, \
    split_elements_in_comparison, split_elements_in_operations, \
    is_a_number, \
    replace_variable_exact_match

import re
from os.path import dirname
from os.path import abspath

# Hardcoded list, this should be solved
list_of_intrinsics = ["max", "maxloc", "maxval", "min", "minloc", "minval", "epsilon",
                      "isnan", "count", "abs", "mod", "reshape",
                      "atanh", "sqrt", "log",
                      "sum",
                      "erfc",
                      "dsqrt", "cmplx", "transfer"]

list_of_key = ["dim", "mask", "kind", "back"]


def has_intrinsics(string, return_intrinsic_name=False):
    string = string.lower()

    for key in list_of_key:
        if string.count(key):
            key_match = r",\s*[ ,(+-]%s *= *\w" % key
            string = re.sub(key_match, "", string)
    # We just need to check the assignation, not the variable name
    if string.count("="):
        string = string.split("=")[1].strip()

    # Split parenthesis opening
    if not string.count("("):
        return False
    # piece_to_check = string.split("(")[0].strip()

    for intrinsic in list_of_intrinsics:
        if re.search(r'\s*%s\s*\(' % intrinsic, string):
            if return_intrinsic_name:
                return intrinsic
            return True
    return False


# Try and remove intrinsics from around a variable
def clean_from_intrinsics(contents, vault=None):
    if vault:
        intrinsics = vault.intrinsics
    else:
        intrinsics = list_of_intrinsics
    pattern = r"(\w+) *\("
    m = [_m for _m in re.finditer(pattern, contents)]
    ret_val = contents
    if m:
        for mat in reversed(m):
            function = contents[mat.start(1):mat.end(1)]
            if function in intrinsics:
                if function == "null":
                    continue
                arg_of_func = contents[mat.end(0):]

                try:
                    arg_of_intrinsic = close_brackets(arg_of_func)
                    # Bad workaround to fix the case in which the argument is not a vector
                    if arg_of_intrinsic.count(",("):
                        arg_of_intrinsic = arg_of_intrinsic.split(",")[0]
                    intrinsic_call = close_brackets(contents[mat.start(1):])
                except ValueError:
                    return contents
                ret_val = contents.replace(intrinsic_call, arg_of_intrinsic)
                if has_intrinsics(ret_val):
                    try:
                        ret_val = clean_from_intrinsics(ret_val)
                    except RecursionError:
                        return contents
                else:
                    return ret_val
            elif function == "real":
                arguments = find_call_arguments(contents)
                return arguments[0]
    return ret_val


# Checks that the argument is and rpe_var and returns the right fix
def fix_intrinsic_call_arguments(implement_rpe_file, argument, replacement, routine, cast=False):
    if argument.lower().count("already_fixed_"):
        return replacement

    argument_type = type_of_contents(argument, routine=routine, vault=implement_rpe_file.source_info)

    # No need to fix the argument
    if argument_type != 'rpe_var':
        return replacement

    if is_call_to_function(argument):
        return replace_variable_exact_match(argument, "real(" + argument + ")", replacement)
    else:
        if not cast:
            return replace_variable_exact_match(argument, argument + "%val", replacement)
        else:
            return replace_variable_exact_match(argument, "real(" + argument + ")", replacement)


# Fix all the intrinsics function that are not overloaded in the RPE library
def fix_intrinsic_calls(implement_rpe_file):
    current_block = CurrentBlock(implement_rpe_file.module.main())
    for _index, _line in enumerate(implement_rpe_file.lines):

        # Cycle through the matches, that can be more than one in a line
        replacements = []
        pieces_to_replace = []
        matches_start_list = []
        mask = literal_mask(_line)
        for intrinsic in list_of_intrinsics:

            # Search for the instrinsic
            fun = r"[ ,(+-=*](%s *)\(" % intrinsic

            matches = re.finditer(fun, _line, flags=re.I)
            matches_start = [m.start(1) for m in matches]

            if matches_start:
                for start in matches_start:
                    if not mask[start]:
                        matches_start_list.append(start)

        if not matches_start_list:
            current_block = current_block.in_which_block(_line, vault=implement_rpe_file.source_info)
            continue
        else:
            matches_start_list.sort(reverse=True)
            for start in matches_start_list:
                # Save the piece that need change
                pieces_to_replace.append(_line[start:].strip())

                # Current index
                i_match = len(pieces_to_replace) - 1
                # Remove initial minus sign (-)
                if pieces_to_replace[i_match][0] == "-":
                    pieces_to_replace[i_match] = pieces_to_replace[i_match][1:]
                # Remove brackets if they surrounds the argument
                if pieces_to_replace[i_match][0] == "(":
                    pieces_to_replace[i_match] = pieces_to_replace[i_match][1:]
                pieces_to_replace[i_match] = close_brackets(pieces_to_replace[i_match])
                _line = _line[:start] + _line[start:].replace(pieces_to_replace[i_match],
                                                              "ALREADY_FIXED_" + str(i_match))
                # Split the calls argument
                number_of_arguments, intervals = find_argument_intervals(pieces_to_replace[i_match])
                # Vector that will contain the changed pieces
                replacements.append(pieces_to_replace[i_match])

                for arg_id in range(number_of_arguments):
                    argument = pieces_to_replace[i_match][intervals[arg_id][0]:intervals[arg_id][1]]
                    if is_a_number(argument):
                        continue

                    # Check if the argument has to be split
                    elements = split_elements_in_comparison(argument)
                    if elements is None:
                        elements = split_elements_in_operations(argument)

                    if elements:
                        for element in elements:
                            replacements[i_match] = fix_intrinsic_call_arguments(implement_rpe_file,
                                                                                 element,
                                                                                 replacements[i_match],
                                                                                 current_block.routine)
                    else:
                        replacements[i_match] = fix_intrinsic_call_arguments(implement_rpe_file,
                                                                             argument,
                                                                             replacements[i_match],
                                                                             current_block.routine,
                                                                             cast=True)

        # for i_match, replacement in enumerate(replacements):
        for i_match, (piece_to_replace, replacement) in reversed(
                list(enumerate(zip(pieces_to_replace, replacements)))):
            _line = _line.replace("ALREADY_FIXED_" + str(i_match), piece_to_replace)
            if not pieces_to_replace == replacements:
                # Starting from the end, and substituting just first match we avoid re-substituting matches
                _line = _line.replace(piece_to_replace, replacement, 1)
        implement_rpe_file.lines[_index] = _line


def load_intrinsics():
    package_directory = dirname(abspath(__file__))
    # Hardcoded path to file.
    with open(package_directory + "/../AdditionalFiles/fortran_intrinsics") as f:
        return [re.search(r"(\w+)", l).groups(0)[0].lower() for l in f]
