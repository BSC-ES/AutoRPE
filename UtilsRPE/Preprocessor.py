import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.CallManager as CallManager
import re


def clean_sources(input_file_list):
    """  Remove comments, empty lines and old style declaration"""
    n_of_file = len(input_file_list)
    for index, file in enumerate(input_file_list):
        print("\rFormatting file %i/%i  %20s" % (index + 1, n_of_file, file.filename), end="")
        clean(file)


def clean(file):
    # Remove all comments from all the lines
    remove_all_comments(file)
    # Deletes all the empty lines
    file.lines = remove_empty_lines(file.lines)
    # Merges commands split on multiples lines
    file.lines = merge_lines(file.lines)
    # Split multiple command lines
    split_lines(file)
    # Split lines with more than one declaration
    split_declarations(file)

    # # Just needed for old Nemo version
    # if replace_wrk_alloc:
    #     replace_workalloc_in_file(file)

    # Remove parameter assignation F77 style
    _remove_F77_parameter_declaration(file)
    # Substitutes all multiple spaces with single spaces
    remove_multiple_space(file)
    # Put text back together
    file.rebuild_text()


def split_lines(file):
    """Split into multiple lines multiple-command lines"""
    for index, line in enumerate(file.lines):
        if line.count(";"):
            # Create a mask to avoid considering semicolons in strings
            mask = MaskCreator.literal_mask(line)
            # Substitutes semicolons with \n command
            match = re.finditer(r";", line)
            semicolons = [m.start() for m in match if not mask[m.start()]]
            # Always substitute from the last match, to avoid changes in indexing
            for i_sem in semicolons[::-1]:
                line = line[:i_sem] + "\n" + line[i_sem + 1:]
            file.lines[index] = line
    # This will take care of translating \n command into different lines
    file.rebuild_text()


def remove_multiple_space(file):
    import itertools
    for index, line in enumerate(file.lines):
        match_index = [[i.start(), i.end()] for i in re.finditer('\\s\\s+', line)][::-1]
        if match_index:
            literal_masks = MaskCreator.literal_mask(line)
            line = list(itertools.chain.from_iterable([list(piece) for piece in list(line)]))
            for mi in match_index:
                if not literal_masks[mi[0]]:
                    line[mi[0]:mi[1]] = " "
            file.lines[index] = "".join(line)


def split_declarations(file):
    import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
    # Split declarations of variables putting a single variable in each line
    _index = 0
    length = len(file.lines)
    while _index < length:
        line = file.lines[_index]
        line = MaskCreator.remove_literals(line)
        if line.count("::") and not re.search(RegexPattern.string_array_initialization, line):
            attributes, arguments = line.split("::")
            arguments = CallManager.find_call_arguments("c(%s)" % arguments)
            if len(arguments) > 1:
                new_line = "%s :: %s" % (attributes, arguments[0])
                file.lines[_index] = new_line
                for argument in arguments[1:]:
                    new_line = "%s :: %s" % (attributes, argument)
                    file.lines.insert(_index + 1, new_line)
                    length += 1
                    _index += 1

        _index += 1
    file.rebuild_text()


def remove_all_comments(file):
    # Remove comments from a file
    for _index, _line in enumerate(file.lines):
        file.lines[_index] = BasicFunctions.remove_comments(_line)


def _remove_F77_parameter_declaration(file):
    # If parameter declaration is made in Fortran 77 style
    pattern = '^\s*PARAMETER\s*\(\s*[\w+=\s*]'

    for line_index, line in enumerate(file.lines):

        # Search for lines with the 'PARAMETER' statement
        match = re.match(pattern, line, re.I)
        if match:
            param_line = line.replace(")", "")

            # Store parameter names
            parameters_name = [parameter.split("=")[0].strip() for parameter in
                               param_line.split("(")[1].split(",")]

            # Store parameter values
            parameters_val = [parameter.split("=")[1].strip() for parameter in
                              param_line.split("(")[1].split(",")]

            for parameter_name, parameter_value in zip(parameters_name, parameters_val):

                # Search for each parameter declaration backward in the file
                for dec_line_index, dec_line in enumerate(reversed((file.lines[:line_index]))):
                    parameter_pattern = '.*::\s*' + parameter_name + '$'
                    param_declaration = re.match(parameter_pattern, dec_line, re.I)
                    if (line_index - dec_line_index - 1) == 0:
                        raise AssertionError("declaration of parameter %s not found in file %s" % (
                            parameter_name, file.filename))
                    # Put back in place the parameter attribute and assign the parameter vale
                    if param_declaration:
                        # Add param statement
                        piece_to_replace = dec_line.split('::')[0]
                        replacement = "%s, parameter " % piece_to_replace
                        dec_line = dec_line.replace(piece_to_replace, replacement)

                        # Add param assignation
                        dec_line = dec_line + "=" + parameter_value

                        # Substitute the line
                        file.lines[line_index - dec_line_index - 1] = dec_line

                        break

            # Delete parameter declaration
            file.lines[line_index] = ""


def merge_lines(_lines):
    """
    Given a file, puts back on the same line commands split with a &
    """
    for _index, _line in enumerate(_lines):

        line = _lines[_index]
        if not line:
            continue
        if line[0] == "#":
            continue
        if line.count("&"):
            i = 1
            while line and line.strip()[-1] == "&":
                line1 = line
                line2 = _lines[_index + i]
                line = line1.replace("&", "").rstrip() + line2
                i += 1
            line = line.replace("&", "")
            _lines[_index] = line
            # # A commands to delete unnecessary spaces (gives some problems right now)
            # line = re.sub(", +", ", ", line)
            # line = re.sub(":  +", ":  ", line)
            # _lines[_index] = line
            for j in range(1, i):
                _lines[_index + j] = ""
    _lines = remove_empty_lines(_lines)
    return _lines


def remove_empty_lines(_lines):
    """
      Remove empty strings from list of strings
    """
    return [_l for _l in _lines if _l.strip()]
