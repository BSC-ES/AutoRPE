import AutoRPE.UtilsRPE.BasicStructures as BasicStructures
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.Error as Error
import re

Fortran_builtins = ["dimension", "intent", "type", "if", "elseif", "while", "allocate", "deallocate", "write", "read", "open", "inquire", "close", "where", "case", "character", "format", "flush", "rewind"]

def call_to_subroutine(string):
    """ Return the list strings corresponding to the list of calls made in line"""
    ret_val = []
    string = BasicFunctions.remove_if_condition(string)
    # In non preprocessed files calls can be made sequentially, like "call call1; call call2; ..."
    for call in string.split(";"):
        match = re.search(RegexPattern.call_to_subroutine, call, re.I)
        if match:
            ret_val.append(BasicFunctions.close_brackets(string[string.index(match.group().strip()):]))
    return ret_val


def calls_to_functions(string, procedure, vault):
    """ Return the list strings corresponding to the list of functions called in line"""
    if procedure:
        module_name = procedure.module.name
    else:
        module_name = None

    # line without literals to avoid parenthesis inside strings and other ugly stuff
    no_literal_line = BasicFunctions.remove_literals(string)
    ret_val = []

    if re.search(".*function .*", string, re.IGNORECASE):
        return ret_val
    if re.search(".*subroutine.*", string, re.IGNORECASE):
        return ret_val
    # Avoid structures to be identified as subprogram
    try:
        no_literal_line = BasicFunctions.replace_structures(no_literal_line)
    except AttributeError:
        pass
    pattern = RegexPattern.call_to_function
    matches = [m for m in re.finditer(pattern, no_literal_line, flags=re.I)]
    if matches:
        if vault:
            for m in matches:
                fun_name = m.groups()[0]
                try:
                    vault.get_procedure_by_name(fun_name, module_name)
                except Error.ProcedureNotFound:
                    # TODO: Think a way to avoid having nf90 exceptions inside functions
                    if not fun_name.lower().find("nf90_") == 0:
                        continue
                function_call = BasicFunctions.close_brackets(string[string.index(fun_name):])
                ret_val.append(function_call)
        else:
            for m in matches:
                function_call = BasicFunctions.close_brackets(string[string.index(m.group(1)):])
                ret_val.append(function_call)

    return ret_val


def is_call_to_function(contents, procedure=None, vault=None):
    """
    This function first does a first filter checking that the syntax is similar to a function call and afterwards
    uses one of the two possible approaches, depending on having a vault available or not.
    """
    m = re.match(RegexPattern.call_to_function, contents, re.I)
    if m:
        if contents == BasicFunctions.close_brackets(contents):
            arguments = find_call_arguments(contents)
            # If argument is a slice then is an array
            for arg in arguments:
                if re.match(r"\w*:\w*", arg):
                    return False
            # In case there are no arguments, for sure it is a function and not an array
            if not arguments:
                return True
            # Otherwise, use one of the two approaches
            if vault is not None:
                return is_call_to_function_vault(contents, procedure, vault)
            else:
                return is_call_to_function_no_vault(contents)
    return False


def find_called_subroutine(string):
    match = re.search(RegexPattern.call_to_subroutine, string, flags=re.I)
    try:
        return match.group(1).strip()
    except AttributeError:
        raise Error.ProcedureNotFound("The string %s seems not to contain a call to sbr. Please check." % string)


def find_called_function(string):
    return string[:string.find("(")].strip()


def strip_call_arguments(_line):
    # Description: Given a string with a comma separated arguments,
    # extract the list of arguments getting rid of the parenthesis
    # Input: String with subroutine declaration
    # Output: List with arguments
    op = [i for i, x in enumerate(_line) if x == "("]
    cp = [i for i, x in enumerate(_line) if x == ")"]
    _line = _line[op[0] + 1:cp[-1]]
    op = [i for i, x in enumerate(_line) if x == "("]
    cp = [i for i, x in enumerate(_line) if x == ")"]
    commas = [i for i, x in enumerate(_line) if x == ","]
    splitted_line = [char for char in _line]
    for n in commas:
        if len([x for x in op if x < n]) == len([x for x in cp if x < n]):
            splitted_line[n] = "#"
    _line = "".join(splitted_line)
    return [_x.strip() for _x in _line.split("#")]


def find_call_arguments(string):
    n_arg, ints = find_argument_intervals(string)
    if n_arg == 0:
        return None
    if ints:
        arguments = [string[interval[0]:interval[1]].strip() for interval in ints]
        return [x for x in arguments if x]
    else:
        return None


def find_argument_intervals(string, _field=None):
    # Given a line with a call to a function, give the index intervals of the different arguments.

    # Mask to avoid scanning inside strings
    mask = BasicFunctions.literal_mask(string)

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

    splitted_line = [c for c in arguments_text]

    commas = []
    mask = BasicFunctions.literal_mask(arguments_text)
    for i, c in enumerate(splitted_line):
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
                splitted_line[n] = "#"
                argument_separating_commas.append(n)

    # Displacing the argument_separating_commas to match the original line
    argument_separating_commas = [_x + start + 1 for _x in argument_separating_commas]
    # Adding first and last elements
    argument_separating_commas = [start] + argument_separating_commas + [end + 1]

    # Constructing intervals
    intervals = [(argument_separating_commas[i], argument_separating_commas[i + 1] - 1) for i in
                 range(len(argument_separating_commas) - 1)]
    if _field is not None:
        if len(intervals) <= _field:
            return len(intervals), None
        else:
            return len(intervals), intervals[_field]
    else:
        return len(intervals), intervals


def is_call_to_function_no_vault(contents):
    """
    This function tries to identify if a certain string is a call to a function or it's an array.
    We don't rely on nothing else than the string itself.
    """
    arguments = find_call_arguments(contents)
    for argument in arguments:
        if argument == ":":
            return False
    # TODO: This will wrongly identify arrays with integer incices as functions.
    return True


def is_call_to_function_vault(contents, procedure, vault):
    from AutoRPE.UtilsRPE.Getter import get_variable
    """
    This function tries to identify if a certain string is a call to a function or it's an array.
    We rely on knowing in which procedure we are and having a vault available.
    """
    pattern = r"[-+]* *(\w+) *\("
    function_name = re.match(pattern, contents).group(1)

    # Its a call to an instrinsc
    if function_name.lower() in vault.list_of_intrinsics:
        return True
    if procedure.get_variable_by_name(function_name):
        return False

    # Search for a procedure with the same name
    try:
        vault.get_procedure_by_name(function_name, procedure.module.name)
        return True
    except Error.ProcedureNotFound:
        pass

    # Search in the whole vault a variable with the same name
    try:
        var = vault.get_variable_by_name(function_name, procedure)
        if var.name == var.procedure.name:
            print("Wait a minute!")
        return False
    except Error.VariableNotFound:
        # TODO: Here we are assuming that if it has not been identified neither as a function existing in the vault
        # TODO: nor a variable existing in the vault it corresponds to an external function. In case this assumption is not
        # TODO: True, this should be fixed.
        return True

#
# def get_function(string, procedure, vault):
#     # line without literals to avoid parenthesis inside strings and other ugly stuff
#     string = BasicFunctions.remove_literals(string)
#     to_return = []
#     if re.search(".*function .*", string, re.IGNORECASE):
#         return to_return
#     if re.search(".*subroutine.*", string, re.IGNORECASE):
#         return to_return
#     # Avoid structures to be identified as subprogram
#     try:
#         string = BasicFunctions.replace_structures(string)
#     except AttributeError:
#         pass
#     pattern = RegexPattern.call_to_function
#     matches = [m for m in re.finditer(pattern, string, flags=re.I)]
#     if matches:
#         for m in matches:
#             function_name = m.groups()[0]
#             # Does not identify return values of function as function
#             if function_name == procedure.name:
#                 continue
#             try:
#                 # fun = vault.get_procedure_by_name(fun_name, procedure)
#                 function = vault.procedures_dictionary[function_name]
#                 if len(function) > 1:
#                     function = [f for f in function if f.module.name == procedure.module.name]
#                 function = function[0]
#                 if isinstance(function, BasicStructures.Function):
#                     to_return.append(function)
#                 if isinstance(function, BasicStructures.Interface):
#                     if isinstance(function.subprogram[0], BasicStructures.Function):
#                         to_return.append(function)
#             except KeyError:
#                 pass
#     return to_return

#
def get_function(string, procedure, vault):
    from AutoRPE.UtilsRPE.NatureDeterminer import is_function_declaration_statement
    # Avoid structures to be identified as subprogram
    try:
        string = BasicFunctions.replace_structures(string)
    except AttributeError:
        pass
    if string.count("::") or is_function_declaration_statement(string):
        return []
    return get_subprogram(string, procedure, vault, RegexPattern.call_to_function, BasicStructures.Function)


def get_subroutine(string, procedure, vault):
    return get_subprogram(string, procedure, vault, RegexPattern.call_to_subroutine, BasicStructures.SubRoutine)


def get_subprogram(string, procedure, vault, regex_pattern, procedure_type):
    string = BasicFunctions.remove_literals(string)
    to_return = []
    unknown_subprogram = []
    # Check is not a function or subroutine declaration, to avoid matching with functions syntax
    if re.search(RegexPattern.subprogram_declaration, string, re.MULTILINE | re.IGNORECASE):
        return to_return

    matches = [m for m in re.finditer(regex_pattern, string, flags=re.I)]
    if matches:
        for m in matches:
            subprogram_name = m.groups()[0]
            # Just if is a function we are looking for, check is not a variable or a builtin function
            if procedure_type == BasicStructures.Function:
                # Match the ret val of a function and fortran Instrinsics
                if subprogram_name == procedure.name or subprogram_name.lower() in Fortran_builtins + vault.list_of_intrinsics:
                    continue
                try:
                    var = vault.variables_dictionary[subprogram_name]
                    # Match variables ensuring that it is not the ret_val of a function with the same name
                    if var[0].procedure.name != var[0].name:
                        continue
                except KeyError:
                    pass
            try:
                subprogram = vault.procedures_dictionary[subprogram_name]
                if len(subprogram) > 1:
                    subprogram = [s for s in subprogram if s.module.name == procedure.module.name]
                subprogram = subprogram[0]
                if isinstance(subprogram, procedure_type):
                    to_return.append(subprogram)
                elif isinstance(subprogram, BasicStructures.Interface):
                    if isinstance(subprogram.subprogram[0], procedure_type):
                        to_return.append(subprogram)
                else:
                    Error.ProcedureNotFound("The subprogram %s could not be found", subprogram_name)
            except KeyError:
                # Check if is an already stored procedure
                try:
                    to_return.append(vault.external_procedures[subprogram_name])
                except KeyError:
                    unknown_subprogram.append(subprogram_name)

        # Return all the unknown found in line
        if unknown_subprogram:
            raise Error.ProcedureNotFound(unknown_subprogram)
    return to_return
