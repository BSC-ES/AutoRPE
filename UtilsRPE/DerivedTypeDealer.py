import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.CurrentBlock as CurrentBlock
import AutoRPE.UtilsRPE.BasicStructures as BasicStructures
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.Getter as Getter
import AutoRPE.UtilsRPE.Inserter as Inserter
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import  AutoRPE.UtilsRPE.Error as Error

import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision

import re


def in_which_type_definition(_line, type_def):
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

def _call_to_derived_type_constructor(line, module_name, vault):
    line = BasicFunctions.remove_literals(line)
    pattern = RegexPattern.assignation_to_DT
    matches = re.finditer(pattern, line, flags=re.I)
    if matches:
        for m in matches:
            fun_name = m.groups()[0]
            try:
                procedure = vault.get_procedure_by_name(fun_name, module_name)
                if isinstance(procedure, BasicStructures.DerivedType):
                    return procedure
            except Error.ProcedureNotFound:
                pass
    return None

def fix_type_conversion(implement_rpe_file):
    current_block = CurrentBlock.CurrentBlock(implement_rpe_file.module.main)
    for line_index, line in enumerate(implement_rpe_file.lines):
        function_calls = _call_to_derived_type_constructor(line, current_block.module_name,
                                                         vault=implement_rpe_file.source_info)
        if not function_calls:
            # If not, look if the code is entering or exiting a routine block
            current_block = current_block.in_which_block(line, vault=implement_rpe_file.source_info)
        else:
            # Fix function calls (line_index
            temporal_line = line
            for call in function_calls:
                called_function = CallManager.find_called_function(call)
                called_arguments = CallManager.find_call_arguments(call)
                if not called_arguments:
                    continue

                procedure = implement_rpe_file.source_info.get_procedure_by_name(called_function, current_block.module_name)
                if isinstance(procedure, BasicStructures.DerivedType):
                    pass
                else:
                    raise TypeError("The %s procedure does not have the DerivedType type" % procedure.name)

                temporal_call = call
                for argument_index, argument in enumerate(called_arguments):
                    # TODO: Probably should find a better solution, the code should not identify an array as a
                    # Todo: ... function even if the name coincides. sbcice_lim and lib_fortran fail without it
                    if argument == ":":
                        continue
                    argument_type = Getter.get_type_of_contents(argument, current_block.procedure,
                                                                vault=implement_rpe_file.source_info)
                    dummy_argument = procedure.get_variable_by_position(argument_index)
                    if not dummy_argument:
                        raise AssertionError("Variable not found in position: %i" % argument_index)
                    if argument_type == dummy_argument.type:
                        continue
                    elif argument_type in VariablePrecision.real_types and dummy_argument.type == "rpe_var":
                        temporal_call = Inserter.add_rpe_to_argument(temporal_call, argument_index)
                    else:
                        raise AssertionError("Types do not coincide and the case is not considered %s %s" % (
                            argument_type, dummy_argument.type))
                temporal_line = temporal_line.replace(call, temporal_call)
            implement_rpe_file.lines[line_index] = temporal_line
    implement_rpe_file.rebuild_text()
