import AutoRPE.UtilsRPE.CurrentBlock as CurrentBlock
from AutoRPE.UtilsRPE.ObtainSourceFileInfo import ReadSourceFile
from AutoRPE.UtilsRPE.BasicStructures import SubRoutine, Interface, Function
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
from AutoRPE.UtilsRPE.Counter import Counter
from AutoRPE.UtilsRPE.Splitter import split_semicolon, split_elements_in_operations, split_read_arguments, \
    split_line_container_and_arguments, split_array_in_write_arguments
from AutoRPE.UtilsRPE.Getter import get_type_of_contents, get_interface_from_arguments, is_keyword_argument
from AutoRPE.UtilsRPE.NatureDeterminer import has_intrinsics, is_a_number, has_operations, strip_from_intrinsic
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.Inserter as Inserter
from AutoRPE.UtilsRPE.TemporalVariable import use_temporal_variable
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.PointerDealer as PointerDealer
import AutoRPE.UtilsRPE.DerivedTypeDealer as DerivedTypeDealer
import AutoRPE.UtilsRPE.IntrinsicsDealer as IntrinsicDealer
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
from AutoRPE.UtilsRPE.Vault import Vault
import re


def Implement_RPE(path_to_input_sources, path_to_output_sources, blacklist=[]):
    # Changes all the real declaration for RPE declaration
    implementer = ImplementRPE(path_to_input_sources, path_to_output_sources, blacklist)

    # Fix the problem the changes implied
    implementer.fix_sources()

    # "use rpe_emulator" statement is inserted
    Inserter.insert_use_rpe_statement(implementer.vault)

    # Insert precision specification into sources
    Inserter.add_sbits_to_rpe_variables(implementer.vault)

    # Add the read_precisions module into a file (should be accessible for all the other modules)
    Inserter.insert_read_precisions_module_to_file_and_save(path_to_output_sources, implementer.vault)

    # Create the read_precisions.f90 module
    Inserter.create_read_precisions_module(path_to_output_sources, implementer.vault)

    return implementer.vault


class ImplementRPE:
    def __init__(self, path_to_input_sources, path_to_output_sources, blacklist=[]):
        self.file_list = self.load_sources(path_to_input_sources)
        self.output_path = path_to_output_sources
        self.blacklist = blacklist
        # Replaces real declaration with RPE declaration
        self._replace_real_with_RPE_declaration()
        # Parse the sources and obtain all info
        self.vault = Vault(path_to_output_sources)

    def load_sources(self, path_to_input_sources):
        from os import listdir
        from os.path import join
        ord_list = listdir(path_to_input_sources)
        ord_list.sort()
        file_list = [ReadSourceFile(join(path_to_input_sources, filename)) for filename in
                     ord_list if
                     filename.count(".f90") and filename[0][0] != "."]
        return file_list

    def _replace_real_with_RPE_declaration(self):
        n_of_file = len(self.file_list)
        for index, f in enumerate(self.file_list):
            if f.filename not in self.blacklist:
                print("\rFormatting file and replacing reals %i/%i  %20s" % (index + 1, n_of_file, f.filename), end="")

                # Replace real declarations with type(rpe_var)
                self._replace_real_declaration_with_RPE(f)

                # Workaround for parameters
                self._replace_parameter_declaration_with_RPE(f)
            f.save_modified_file(self.output_path)

    def _replace_real_declaration_with_RPE(self, source_file):
        # Look at each line for REAL variable declarations and replace it with type(rpe_var)
        for _index, line in enumerate(source_file.lines):
            _match = re.search(RegexPattern.general_real_declaration, line, flags=re.I)
            if _match:
                _match_real_with_prec = re.search(RegexPattern.real_with_precision_declaration, line, flags=re.I)
                if _match_real_with_prec:
                    real_type = _match_real_with_prec.groups()[0]
                    line = line.replace(real_type, "type(rpe_var)")
                    source_file.lines[_index] = line
                else:
                    _match = re.search(RegexPattern.pure_real_declaration, line, flags=re.I)
                    if _match:
                        real_type = _match.groups()[0]
                    else:
                        raise Exception
                    line = line.replace(real_type, "type(rpe_var)")
                    source_file.lines[_index] = line
        source_file.rebuild_text()

    def _replace_parameter_declaration_with_RPE(self, source_file):
        # If there's an assignation whe have to find a workaround
        for _index, line in enumerate(source_file.lines):
            if re.search('^[^\!]*type\(rpe_var\).*::.*=', line, flags=re.I):
                arguments = line.split("::")[1]

                type_of_exception = self._find_kind_of_parameter_exception(arguments)

                # The assignation is made through a real number
                if type_of_exception == 'is_a_number':
                    piece_to_replace = arguments.split("=")[1].strip()
                    replacement = " rpe_var( 52, %s ) " % piece_to_replace
                    source_file.lines[_index] = line.replace(piece_to_replace, replacement)
                # The assignation is made with a RPE variable
                elif type_of_exception == "regular":
                    piece_to_replace = arguments.split("=")[1].strip()
                    # take the real part of the RPE var
                    piece_to_replace_real = " %s%%val " % piece_to_replace
                    replacement = " rpe_var( 52, %s ) " % piece_to_replace_real
                    source_file.lines[_index] = Inserter.replace_variable_exact_match(piece_to_replace, replacement, line)
                elif type_of_exception == "multiple_variables":
                    for argument in arguments.split(","):
                        piece_to_replace = argument.split("=")[1].strip()
                        replacement = " rpe_var(  52, %s ) " % piece_to_replace
                        line = line.replace(piece_to_replace, replacement)
                    source_file.lines[_index] = line
                elif type_of_exception == "array_initialization":
                    # Keep just the right part of  assignation avoid error when dimensions are specified
                    piece_to_replace = arguments.split("=")[1].strip()
                    replacement = Inserter.add_rpe_var_to_arguments(piece_to_replace)

                    source_file.lines[_index] = line.replace(piece_to_replace, replacement)
                elif type_of_exception == "array_reshape":
                    array = arguments.split("[")[1]
                    array = array.split("]")[0]

                    # List the unique arguments inside the reshape function
                    arguments_in_reshape = list(set([a.strip() for a in array.split(",")]))

                    # Add the rpe_var cast into each one of them
                    for arg in arguments_in_reshape:
                        piece_to_replace = arg.strip()
                        replacement = " rpe_var(  52, %s ) " % piece_to_replace
                        line = line.replace(piece_to_replace, replacement)
                    source_file.lines[_index] = line
                elif type_of_exception == "has_operation":
                    piece_to_replace = arguments.split("=")[1].strip()
                    # Get the elements in operation
                    split_elements = split_elements_in_operations(piece_to_replace)
                    replacement = " rpe_var(  52, %s ) " % piece_to_replace
                    for element in split_elements:
                        operand = element.strip()

                        # If is a real
                        if not is_a_number(operand):
                            operands_real_part = " %s%%val " % operand
                            replacement = Inserter.replace_variable_exact_match(operand, operands_real_part, replacement)
                    line = line.replace(piece_to_replace, replacement)
                    source_file.lines[_index] = line
                elif type_of_exception == 'has_intrinsics':

                    # Get the name of the intrinsic to split the line
                    intrinsic_name = has_intrinsics(arguments, True)
                    piece_to_replace = arguments.split(intrinsic_name)[1].strip()

                    # Match the name of the RPE variable inside the parenthesis
                    p = re.search('\((.*?)\)', piece_to_replace)
                    piece_to_replace = p.group(1)

                    # Get the real part of the RPE variable
                    replacement = " %s%%val " % piece_to_replace

                    # Substitute the mach back in the line
                    line = line.replace(piece_to_replace, replacement)
                    piece_to_replace = line.split("=")[1].strip()

                    # Add the cast to RPE var
                    replacement = " rpe_var( 52, %s ) " % piece_to_replace

                    # Save changes
                    source_file.lines[_index] = line.replace(piece_to_replace, replacement)
                    # self.lines[_index] = line
                elif type_of_exception == "already_fixed":
                    continue
        source_file.rebuild_text()

    def fix_sources(self):

        for module in self.vault.modules:
            # Process intrinsic calls
            IntrinsicDealer.fix_intrinsic_calls(module, self.vault)
            # self.fix_intrinsic_functions(module)
            # Process implicit function
            self._fix_implicit_functions(module)
            # Process routine calls
            self._fix_subroutines(module)
            # Process function calls
            self._fix_functions(module)

            DerivedTypeDealer.fix_type_conversion(module, self.vault)

            self._fix_data_statement(module)

            # Process read and write calls
            self._fix_read_and_write_calls(module)
            # Fix pointer assignations
            PointerDealer.fix_pointer_assignations(module, self.vault)

    def _fix_data_statement(self, module):
        changed_something = False
        current_block = CurrentBlock.CurrentBlock(module.main)
        # If there's an assignation whe have to find a workaround
        for _index, line in enumerate(module.lines):
            match = re.search(r'^( *)data +(.*) +/(.*)/', line, flags=re.I)
            if match:
                spaces, var_name, values = match.groups(0)
                if var_name.count(","):
                    var_type = get_type_of_contents(var_name.split(",")[0], procedure=current_block.procedure,
                                                    vault=self.vault)
                else:
                    var_type = get_type_of_contents(var_name, procedure=current_block.procedure, vault=self.vault)
                if var_type != "rpe_var":
                    continue
                values = ",".join(["rpe_var(52, %s)" % x for x in values.split(",")])
                module.lines[_index] = "%sdata %s /%s/" % (spaces, var_name, values)
                changed_something = True
            else:
                current_block.in_which_block(line, vault=self.vault)
        if changed_something:
            module.rebuild_text()

    def _fix_read_calls(self, module):
        current_block = CurrentBlock.CurrentBlock(module.main)
        pattern = "[^\w](read *\(.*)"
        for line_index, line in enumerate(module.lines):
            matches = re.search(pattern, line, re.IGNORECASE)
            if re.search("write *\(", line, re.I):
                continue
            if matches:
                read_call = BasicFunctions.close_brackets(matches.groups(1)[0])
                # Remove the read call
                read_arguments = line[matches.start(1):].replace(read_call, "")
                # Continue just if arguments follow the call
                if not read_arguments:
                    continue
                replacement = read_arguments.replace(" ", "")
                arguments = split_read_arguments(replacement)

                # Check the argument type and replace just if is an rpe
                for argument_index, argument in enumerate(arguments):
                    argument_type = get_type_of_contents(argument, procedure=current_block.procedure,
                                                         vault=self.vault)
                    if argument_type == "rpe_var":
                        replacement = Inserter.replace_variable_exact_match(argument, argument + "%val", replacement)

                # Rebuilt the line
                # self.lines[line_index] = read_call + " " + read_arguments
                module.lines[line_index] = line.replace(read_arguments, replacement)
            else:
                current_block.in_which_block(line, vault=self.vault)

    def _fix_write_calls(self, module):
        current_block = CurrentBlock.CurrentBlock(module.main)
        pattern = "^[^\!]*\s*write\([^()]*\) (.*)."

        for line_index, line in enumerate(module.lines):
            if re.search("WRITE *\(", line):
                wc = BasicFunctions.close_brackets(line[line.find("WRITE"):])

                line = line.replace(wc, "WRITE()")
            else:
                current_block.in_which_block(line, vault=self.vault)
            matches = re.search(pattern, line.strip(), re.IGNORECASE)
            if matches:
                line_container, arguments = split_line_container_and_arguments(module.lines[line_index])
                if not arguments:
                    continue
                mask = BasicFunctions.literal_mask(line)
                for argument_index, argument in enumerate(arguments):
                    if mask[line.index(argument) + 1]:
                        continue
                    if re.match(RegexPattern.array_in_write_statement, argument):
                        # For calls like  WRITE(numout,9402) (ilci(ji,jj),ilcj(ji,jj),ji=il1,il2)
                        firs_el = split_array_in_write_arguments(argument)[0]
                        argument_type = get_type_of_contents(firs_el, procedure=current_block.procedure,
                                                             vault=self.vault)
                        if argument_type == "rpe_var":
                            raise Error.ExceptionNotManaged("This part of the code does not yet exist")
                        continue
                    argument_type = get_type_of_contents(argument, procedure=current_block.procedure,
                                                         vault=self.vault)
                    if argument_type == "rpe_var":
                        arguments[argument_index] = "real( %s )" % argument
                replacement = ",".join(arguments)
                module.lines[line_index] = line_container.replace("###TOREPLACE###", replacement)

    def _fix_read_and_write_calls(self, module):
        self._fix_read_calls(module)
        self._fix_write_calls(module)

    def _fix_external_call(self, line, procedure):
        temporal_call = BasicFunctions.remove_if_condition(line)
        called_arguments = CallManager.find_call_arguments(temporal_call)
        # In case the procedure is not found, consider it external
        for argument in called_arguments:
            argument_type = get_type_of_contents(argument, procedure, self.vault)
            if argument_type == "rpe_var":
                temporal_call = Inserter.add_val_to_argument2(argument, temporal_call)
        return temporal_call.strip()

    def _fix_subroutines(self, module):
        current_block = CurrentBlock.CurrentBlock(module.main)
        for _index, line in enumerate(module.lines):
            # Check if there is a call to subroutine in line
            sbr_call = CallManager.call_to_subroutine(line)

            if not sbr_call:
                current_block.in_which_block(line, vault=self.vault)
            else:
                # Returns a list, but if the code is preprocessed the list will always have length 1
                sbr_call = sbr_call[0]
                called_arguments = CallManager.find_call_arguments(sbr_call)
                if not called_arguments:
                    continue

                temporal_call = sbr_call
                try:
                    called_subroutine = CallManager.find_called_subroutine(sbr_call)
                    subroutine = self.vault.get_procedure_by_name(called_subroutine, module.module_name)

                    if isinstance(subroutine, Interface):
                        subroutine = get_interface_from_arguments(called_arguments, interface=subroutine,
                                                                  procedure=current_block.procedure,
                                                                  vault=self.vault)
                    for argument_index, argument in enumerate(called_arguments):
                        argument_type = get_type_of_contents(argument.strip(), procedure=current_block.procedure,
                                                             vault=self.vault)
                        if is_keyword_argument(argument):
                            keyword = argument.split("=")[0].strip()
                            dummy_argument = subroutine.get_variable_by_name(keyword)
                        else:
                            dummy_argument = subroutine.get_variable_by_position(argument_index)
                        if argument_type == dummy_argument.type:
                            continue

                        elif argument_type in VariablePrecision.real_types and dummy_argument.type == "rpe_var":
                            if dummy_argument.intent == "in":
                                temporal_call = Inserter.add_rpe_to_argument(temporal_call, argument_index)
                        elif argument_type == "rpe_var" and dummy_argument.type in VariablePrecision.real_types:
                            if dummy_argument.intent == "in":
                                temporal_call = Inserter.add_real_to_argument(temporal_call, argument_index)
                            elif dummy_argument.intent in ["out", "inout"]:
                                temporal_call = Inserter.add_val_to_argument(temporal_call, argument_index)

                except Error.ProcedureNotFound:
                    # In case the procedure is not found, consider it external
                    temporal_call = self._fix_external_call(line, current_block.procedure)

                module.lines[_index] = line.replace(sbr_call, temporal_call)
        module.rebuild_text()

        # Manage exceptions
        # added_lines = 0
        # for line in sorted(exceptions):
        #     for argument, argument_index, dummy_argument, subroutine in exceptions[line]:
        #         current_line = line + added_lines
        #         use_temporal_variable(self, current_line, argument, argument_index, subroutine,
        #                               dummy_argument, temporal_variable_counter)
        #         added_lines += 3
        #     added_lines += 2 * len(exceptions[line])
        # self._rebuild_text()

    def fix_intrinsic_functions(self, module):
        current_block = CurrentBlock.CurrentBlock(module.main)
        for _index, _line in enumerate(module.lines):

            # Cycle through the matches, that can be more than one in a line
            replacements = []
            pieces_to_replace = []
            matches_start_list = []
            mask = BasicFunctions.literal_mask(_line)
            for intrinsic in SourceManager.list_of_intrinsics:

                # Search for the instrinsic
                fun = r"[ ,(+-=*](%s *)\(" % intrinsic

                matches = re.finditer(fun, _line, flags=re.I)
                matches_start = [m.start(1) for m in matches]

                if matches_start:
                    for start in matches_start:
                        if not mask[start]:
                            matches_start_list.append(start)

            if not matches_start_list:
                current_block.in_which_block(_line, self.vault)
                continue
            else:
                matches_start_list.sort(reverse=True)
                for start in matches_start_list:
                    pieces_to_replace.append(BasicFunctions.close_brackets(_line[start:]))
                for piece in pieces_to_replace:
                    intrinsic_arg = strip_from_intrinsic(piece).split(",")
                    for arg in intrinsic_arg:
                        argument_type = get_type_of_contents(arg, current_block.procedure, self.vault)
                        # No need to fix the argument
                        if argument_type != 'rpe_var':
                            continue
                        if re.match("^\w+$", arg):
                            temporal_call = Inserter.add_val_to_argument(temporal_call, argument_index)
                        elif re.match("^\w+ *\([^\(\)]*\)$", argument):
                            temporal_call = Inserter.add_val_to_argument(temporal_call, argument_index)
                        elif not has_operations(argument):
                            temporal_call = Inserter.add_val_to_argument(temporal_call, argument_index)
                        else:
                            temporal_call = Inserter.add_real_to_argument(temporal_call, argument_index)







    def _fix_functions(self, module):
        current_block = CurrentBlock.CurrentBlock(module.main)
        for line_index, line in enumerate(module.lines):
            # Check if there is a call to function
            if re.match("^\s*\w+\s*=.*", line):
                line = line.split("=", 1)[1]
            line = BasicFunctions.remove_if_condition(line)
            if line.lower().count("nf90_"):
                if CallManager.is_call_to_function(line):
                    called_function = CallManager.find_called_function(line)
                    function_call = BasicFunctions.close_brackets(line[line.index(called_function):])
                    temporal_call = self._fix_external_call(line, current_block.procedure)
                    module.lines[line_index].replace(function_call, temporal_call)
                    continue

            called_function = CallManager.get_function(line, current_block.procedure, vault=self.vault)

            if not called_function:
                current_block.in_which_block(line, vault=self.vault)
            else:
                # Fix function calls
                temporal_line = line
                for cf in called_function:

                    # Stores the function call to be substituted
                    function_call = BasicFunctions.close_brackets(line[line.index(cf.name):])
                    called_arguments = CallManager.find_call_arguments(function_call)

                    if not called_arguments:
                        continue

                    temporal_call = function_call
                    if isinstance(cf, Interface):
                        cf = get_interface_from_arguments(called_arguments, interface=cf,
                                                          procedure=current_block.procedure,
                                                          vault=self.vault)

                    for argument_index, argument in enumerate(called_arguments):
                        argument_type = get_type_of_contents(argument, procedure=current_block.procedure,
                                                             vault=self.vault)
                        if is_keyword_argument(argument):
                            keyword = argument.split("=")[0].strip()
                            dummy_argument = cf.get_variable_by_name(keyword)
                        else:
                            dummy_argument = cf.get_variable_by_position(argument_index)

                        if argument_type == dummy_argument.type:
                            continue
                        # Just a cast is needed
                        if dummy_argument.intent == "in":
                            if argument_type in VariablePrecision.real_types and dummy_argument.type == "rpe_var":
                                temporal_call = Inserter.add_rpe_to_argument(temporal_call, argument_index)
                            elif argument_type == "rpe_var" and dummy_argument.type in VariablePrecision.real_types:
                                temporal_call = Inserter.add_real_to_argument(temporal_call, argument_index)
                        # The value of the argument can be modified by the call, if its an rpe pass the val
                        else:
                            if argument_type == "rpe_var" and dummy_argument.type in VariablePrecision.real_types:
                                temporal_call = Inserter.add_val_to_argument(temporal_call, argument_index)

                    temporal_line = temporal_line.replace(function_call, temporal_call)
                module.lines[line_index].replace(line, temporal_line)
        module.rebuild_text()

    def _fix_implicit_functions(self, module):
        current_block = CurrentBlock.CurrentBlock(module.main)

        # Definition: Looks into the sourcefile for routine declarations, storing the name, type,
        # dimensions and optionality of the arguments.
        pattern = r"^ *(\w+) *\([\w, ]*\) *= *(.*)"
        # Look into each line
        for _index, line in enumerate(module.lines):
            m = re.search(pattern, line)
            if m:
                procedure = current_block.procedure
                call = BasicFunctions.close_brackets(line[m.start(1):])
                call_arguments = CallManager.find_call_arguments(call)
                is_function = False
                for argument in call_arguments:
                    argument_type = get_type_of_contents(argument, procedure=procedure, vault=self.vault)
                    if argument_type != "integer":
                        is_function = True
                        break

                if is_function:
                    function_name = CallManager.find_called_function(call)
                    new_function = Function(function_name, module)
                    new_function.type = get_type_of_contents(function_name, procedure=procedure, vault=self.vault)
                    for argument_index, argument in enumerate(call_arguments):
                        var = procedure.get_variable_by_name(argument)
                        var.is_dummy_argument = True
                        var.position = argument_index
                        var.intent = "in"
                        new_function.add_variable(var)

                    Inserter.insert_function(module, new_function, _index)

                    # Now remove var from vault mutable variables
                    for var in self.vault.variables:
                        name = var.name
                        module_name = var.procedure.module.name
                        procedure_name = var.procedure.name
                        if name == function_name and module_name == new_function.module.name and procedure_name == procedure.name:
                            self.vault.variables.remove(var)
                            break

            else:
                current_block.in_which_block(line, vault=self.vault)

    def _find_kind_of_parameter_exception(self, arguments):
        if not arguments.count(","):
            argument = arguments.split("=")[1]
            num_type = is_a_number(arguments)
            if num_type:
                return "is_a_number"
            if has_operations(argument):
                type_of_exception = 'has_operation'
            elif has_intrinsics(argument):
                type_of_exception = 'has_intrinsics'
            else:
                type_of_exception = "regular"
        else:
            if arguments.count("=") > 1:
                type_of_exception = "multiple_variables"
            elif arguments.count("(/"):
                type_of_exception = "array_initialization"
            elif arguments.count("RESHAPE(["):
                type_of_exception = "array_reshape"
            elif re.search(r"= *\[.*\]", arguments):
                type_of_exception = "array_reshape"
            elif arguments.count("rpe_var("):
                type_of_exception = "already_fixed"
            else:
                raise TypeError("Unexpected kind of exception")
        return type_of_exception
