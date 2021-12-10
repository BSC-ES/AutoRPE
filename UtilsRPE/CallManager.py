import AutoRPE.UtilsRPE.BasicStructures as BasicStructures
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.Error as Error
import re


def find_called_function(string):
    return re.match(RegexPattern.call_to_function, string.strip(), re.I).group(1)


def find_call_arguments(string):
    n_arg, ints = find_argument_intervals(string)
    if n_arg == 0:
        return []
    if ints:
        arguments = [string[interval[0]:interval[1]].strip() for interval in ints]
        return [x for x in arguments if x]
    else:
        return []


def find_argument_intervals(string):
    # Given a line with a call to a function, give the index intervals of the different arguments.

    # Mask to avoid scanning inside strings
    mask = MaskCreator.literal_mask(string)

    # Find all opening parenthesis
    op = [i for i, x in enumerate(string) if x == "(" and not mask[i]]
    # Find all closing parenthesis
    cp = [i for i, x in enumerate(string) if x == ")" and not mask[i]]

    if not op and not cp:
        return 0, None

    # Keep only arguments part
    arguments_text = string[op[0] + 1:cp[-1]]
    # Find remaining parenthesis
    start = op[0] + 1
    end = cp[-1]
    op = [i for i, x in enumerate(arguments_text) if x == "("]
    cp = [i for i, x in enumerate(arguments_text) if x == ")"]
    osp = [i for i, x in enumerate(arguments_text) if x == "[" and not mask[i]]
    csp = [i for i, x in enumerate(arguments_text) if x == "]" and not mask[i]]

    # Find commas
    split_line = [c for c in arguments_text]

    commas = []
    mask = MaskCreator.literal_mask(arguments_text)
    for i, c in enumerate(split_line):
        # Had to add this to avoid problems with commas inside strings"
        if c == ",":
            if not mask[i]:
                commas.append(i)

    # For existing commas:
    argument_separating_commas = []
    for n in commas:
        # If comma index n is outside parenthesis (number of openings equal number of closings) substitute
        if len([x for x in op if x < n]) == len([x for x in cp if x < n]):
            if len([x for x in osp if x < n]) == len([x for x in csp if x < n]):
                split_line[n] = "#"
                argument_separating_commas.append(n)

    # Displacing the argument_separating_commas to match the original line
    argument_separating_commas = [_x + start + 1 for _x in argument_separating_commas]
    # Adding first and last elements
    argument_separating_commas = [start] + argument_separating_commas + [end + 1]

    # Constructing intervals
    intervals = [(argument_separating_commas[i], argument_separating_commas[i + 1] - 1) for i in
                 range(len(argument_separating_commas) - 1)]

    return len(intervals), intervals


def is_call_to_function(contents, procedure, vault, exclude_intrinsics=False):
    from AutoRPE.UtilsRPE.NatureDeterminer import is_array
    """
    Identify if a certain string is a call to a function or it's an array.
    """
    # Check if matches the syntax of a function call
    call_to_function = re.match(RegexPattern.call_to_function, contents.strip(), re.I)
    if not call_to_function:
        return False

    # Check brackets match
    if not contents == BasicFunctions.close_brackets(contents):
        return False

    # Check if one of the argument is a slice: then is an array (matches function call syntax)
    if is_array(contents, check_sliced=True):
        return False

    function_name = find_called_function(contents)

    # Match the ret val of a function and fortran builtins (IF(.false.) will match function regex)
    if function_name == procedure.name or function_name.lower() in SourceManager.Fortran_builtins:
        return False

    # If is call to intrinsic
    if function_name.lower() in list(SourceManager.list_of_intrinsics):
        if exclude_intrinsics:
            return False
        else:
            return True

    try:
        vault.procedures_dictionary[function_name]
    except KeyError:
        # Must be a variable
        try:
            var = vault.variables_dictionary[function_name]
            # Match variables ensuring that it is not the ret_val of a function with the same name
            if var[0].procedure.name != var[0].name:
                return False
            else:
                print("Ma che")
        except KeyError:
            # External function, if vault externals have not yet been filled
            raise Error.ProcedureNotFound

    # It is a subprogram
    return True


def get_procedure_inline(line, vault, procedure, only_subroutine=False, only_function=False):

    called_subroutines = []
    called_functions = []

    # Search for calls to subprograms
    if not only_function:
        called_subroutines = _get_subroutine(line, procedure, vault)

    if not only_subroutine:
        called_functions = _get_function(line, procedure, vault)

    return called_subroutines + called_functions


def _get_function(string, procedure, vault):
    from AutoRPE.UtilsRPE.NatureDeterminer import is_function_declaration_statement
    if string.count("::") or is_function_declaration_statement(string):
        return []
    # This will avoid error with regex for functions that has a look ahead with exactly one space
    return _get_subprogram(re.sub('\\s\\s+', r' ', string), procedure, vault, RegexPattern.call_to_function,
                           BasicStructures.Function)


def _get_subroutine(string, procedure, vault):
    return _get_subprogram(string, procedure, vault, RegexPattern.call_to_subroutine, BasicStructures.SubRoutine)


def _get_subprogram(string, procedure, vault, regex_pattern, procedure_type):
    import AutoRPE.UtilsRPE.Getter as Getter
    string = string.strip()
    string = MaskCreator.remove_literals(string)
    to_return = []
    external_subprogram = []
    is_unknown_external = False
    # Check is not a function or subroutine declaration, to avoid matching with functions syntax
    if re.search(RegexPattern.subprogram_declaration, string, re.MULTILINE | re.IGNORECASE):
        return to_return

    # Avoid structures to be identified as subprogram
    purged_string = MaskCreator.mask_arrays_and_structures(string, only_structures=True)[1]
    matches = [m for m in re.finditer(regex_pattern, purged_string, flags=re.I)]
    if matches:
        for m in matches:
            subprogram_name = m.groups()[0]

            # Get the actual call
            call = re.sub(r'\bcall\b', '', BasicFunctions.close_brackets(string[m.start():]), flags=re.I)

            # Check is not a variable, a builtin function or an intrinsic
            if procedure_type == BasicStructures.Function:
                try:
                    function = is_call_to_function(call, procedure, vault, exclude_intrinsics=True)
                    if not function:
                        continue
                except Error.ProcedureNotFound:
                    # An external function was hit, create an external subprogram to be returned as the error
                    is_unknown_external = True
                    subprogram = [procedure_type(subprogram_name, module=None, is_external=True)]

            if not is_unknown_external:
                # We ruled out the possibility of variables or intrinsics: must be a subprogram
                try:
                    subprogram = vault.procedures_dictionary[subprogram_name]
                except KeyError:
                    # An external subroutine was hit, create an external subprogram to be returned as the error
                    is_unknown_external = True
                    subprogram = [procedure_type(subprogram_name, module=None, is_external=True)]

            # Find called arguments
            called_arguments = find_call_arguments(call)

            if len(subprogram) > 1:
                subprogram = [s for s in subprogram if s.module.name == procedure.module.name]

            subprogram = subprogram[0]

            if not isinstance(subprogram, procedure_type):
                # Search for the correct subprogram
                if isinstance(subprogram, BasicStructures.Interface):
                    subprogram = Getter.get_interface_from_arguments(called_arguments,
                                                                     interface=subprogram,
                                                                     procedure=procedure,
                                                                     vault=vault)
                    # If the subprogram is not of the correct type, skip the occurrence
                    if not isinstance(subprogram, procedure_type):
                        continue
                elif isinstance(subprogram, BasicStructures.DerivedType):
                    continue
                else:
                    raise Error.ProcedureNotFound("The subprogram %s could not be found", subprogram_name)

            subprogram_call = create_SubprogramCall(call, called_arguments, subprogram, procedure, vault)
            if is_unknown_external:
                external_subprogram.append(subprogram_call)
            else:
                to_return.append(subprogram_call)
    # Raise an error returning all the unknown subprogram calls found in line
    if external_subprogram:
        raise Error.ProcedureNotFound(external_subprogram)
    return to_return


def create_SubprogramCall(call, called_arguments, subprogram, procedure, vault):
    import AutoRPE.UtilsRPE.Getter as Getter
    import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
    # Interfaces can be called both with function name or the interface name
    subprogram_name = subprogram.name
    if subprogram.interface:
        if re.search(RegexPattern.name_occurrence % subprogram.interface.name, call):
            subprogram_name = subprogram.interface.name
    subprogram_call = BasicStructures.SubprogramCall(call.strip(), subprogram_name, subprogram, procedure)

    for index, argument in enumerate(called_arguments):

        key = False
        try:
            if NatureDeterminer.is_keyword_argument(argument):
                [key, argument] = argument.split("=", 1)
                key = key.strip()
                argument = argument.strip()
                var_type = Getter.get_type_of_contents(argument, procedure=procedure, vault=vault)
            else:
                var_type = Getter.get_type_of_contents(argument, procedure=procedure, vault=vault)
        except Error.VariableNotFound:
            # An external variable has been used
            var_type = "external"

        if not subprogram_call.subprogram.is_external:
            if key:
                dummy_var = subprogram_call.subprogram.get_variable_by_name(key)
            else:
                dummy_var = subprogram_call.subprogram.get_variable_by_position(index)
            subprogram_call.dummy_arguments.append(dummy_var)

        if not var_type == "external":
            if not var_type == "char":
                try:
                    var = Getter.get_variable(argument, procedure=procedure, vault=vault)
                    var_type = var_type if var_type is not None else var.type
                except Error.VariableNotFound:
                    var = None
            else:
                var = None
            arg = BasicStructures.Argument(argument, key, var_type, var)
        else:
            arg = BasicStructures.Argument(argument, type="external", var=None)

        subprogram_call.arguments.append(arg)
    return subprogram_call
