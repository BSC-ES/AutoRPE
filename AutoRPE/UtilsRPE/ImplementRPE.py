from __future__ import annotations
from tqdm import tqdm
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.Getter as Getter
import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
import AutoRPE.UtilsRPE.CallManager as CallManager
import AutoRPE.UtilsRPE.Inserter as Inserter
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.Classes.Vault as Vault
import AutoRPE.UtilsRPE.Classes.Module as Module
import AutoRPE.UtilsRPE.Classes.Procedure as Procedure
import AutoRPE.UtilsRPE.Classes.Subprogram as Subprogram
import AutoRPE.UtilsRPE.Classes.CaseInsensitiveUtils as CaseInsensitiveUtils

from AutoRPE.UtilsRPE.postproc.Formatter import format_fortran_content

from AutoRPE.UtilsRPE.logger import clean_line, logger
import re
from pathlib import Path

# Hardcoded list, this should be solved
list_of_intrinsics_2fix = SourceManager.list_of_intrinsics_2fix
list_of_same_kind_intrinsics = SourceManager.same_kind_intrinsics

def Implement_RPE(path_to_input_sources: str, path_to_output_sources: str, blacklist: list[str],
                  extension:list[str], main_module:str = None) -> ImplementRPE.vault:
    """
    Implements the Reduced Precision Emulator (RPE) for the source code located in `path_to_input_sources`
    and stores the modified sources in `path_to_output_sources`. Additionally, a database (referred to as
    vault) is created to store detailed information about the source code, including functions, subroutines,
    modules, variables and their precisions, and all corresponding dependencies.

    Parameters:
        path_to_input_sources: The directory of the original pre-processed sources.
        path_to_output_sources: The directory where modified sources will be saved.
        blacklist: List of files that should not be modified by the tool.
        extension: List of extensions of the files that should be taken into account by the tool.

    Returns:
        Vault: Database with all the information of the code.
    """
    # Changes all the real declaration for RPE declaration
    implementer = ImplementRPE(path_to_input_sources, path_to_output_sources, blacklist,
                               extension)

    # Look for the precisions file among all modules
    implementer.vault.get_precisions_module()

    # Replaces real declaration with RPE declaration and save files to output sources
    implementer.replace_real_with_RPE_declaration()
    # Fix the problem the changes implied
    implementer.fix_sources()

    # Insert precision specification into sources
    Inserter.add_sbits_to_rpe_variables(implementer.vault, main_module)

    # Make sure all needed kind/precision specifiers are properly imported
    implementer.vault.check_precision_modules()

    # Add the read_precisions and rpe_emulator use statement into all files (should be accessible for all modules)
    Inserter.insert_use_statement(implementer.vault, implementer.blacklist)

    # Save module txt files to disk
    implementer.save_files()

    # Use fortran formatter with the output files
    implementer.format_output_files()

    # Create the read_precisions.f90 module
    Inserter.create_read_precisions_module(path_to_output_sources, implementer.vault)

    return implementer.vault


class ImplementRPE:
    """
    A class to implement the Reduced Precision Emulator (RPE) for Fortran source code.

    This class facilitates modifying Fortran source files to use reduced precision
    emulation, making necessary adjustments to variable declarations, function and
    subroutine calls, interfaces, and more. It also integrates a vault for managing
    metadata about the code, such as variables, subprograms, and modules.

    Attributes:
        output_path (str): The directory where modified sources will be saved.
        blacklist (list): List of filenames or modules to exclude from modification.
        vault (Vault): A database-like object containing detailed information about
            the code structure and dependencies.
    """

    def __init__(self, path_to_input_sources: str, path_to_output_sources: str, blacklist: list[str], extension):
        self.output_path = path_to_output_sources
        self.blacklist = blacklist
        # Parse the sources and obtain all info in the output sources
        self.vault = Vault.create_database(path_to_input_sources, extension, self.blacklist)  

    def save_files(self):
        """
        Saves all modified source files to the output directory specified during initialization.

        This method iterates through all modules in the vault and writes their updated
        content to disk.
        """
        for module in self.vault.modules.values():
            module.save_file(self.output_path)
    
    def format_output_files(self):
        for module in self.vault.modules.values():
            if module.rpe_file:
                module_file_path =  Path(self.output_path) / module.filename
                format_fortran_content(module_file_path)

    def replace_real_with_RPE_declaration(self):
        """
        Replaces declarations of real variables with RPE variables in the source files.

        This method identifies real variable declarations and ensures they are
        converted to `type(rpe_var)` where applicable. It also propagates changes
        to dependent variables while considering constraints such as module
        blacklists and variable usage in external subprograms.
        """
        def ban_condition(variable):
            if variable.is_parameter or variable.is_banned:
                return True
            if variable.is_used_in_external is not None:
                # There are external subprograms which have an interface for mixed call
                # if variable.is_used_in_external.lower() not in SourceManager.allowed_externals:
                if variable.is_used_in_external not in SourceManager.allowed_externals:
                    return True
            # Black list all the variables that belong to black listed modules
            if not variable.module.rpe_file:
                return True
            # If it's a statement function (result variables are stored as variables, should we remove them? #TODO)
            if isinstance(variable.is_retval, Subprogram.Function):
                return True
            return False
        var_found = 0
        # Stores the variables that can't be changed
        unchanged_variables_hash = []
        for v in self.vault.variables:
            if v.type in VariablePrecision.real_id:
                if ban_condition(v):
                    unchanged_variables_hash.append(v.hash_id)
        # Now propagate their dependency
        for hash_id in unchanged_variables_hash:
            var = self.vault.get_variable_from_hash(hash_id)
            for additional_var_hash in var.same_as:
                if not var.module.rpe_file:
                    # Do not propagate if procedure has an interface for mixed or ought to have one
                    if var.procedure.name[-3:] in ['_dp', '_sp'] or var.procedure.name in ['sum3x3_2d',
                                                                                           'sum3x3_3d',
                                                                                           'iom_get_123d',
                                                                                           'set_grid_bounds']:
                        continue

                # This loop could be simplified, but would cause a mem error
                if additional_var_hash not in unchanged_variables_hash:
                    unchanged_variables_hash.append(additional_var_hash)

        for module in self.vault.modules.values():
            if not module.rpe_file:
                continue
            # print("\rReplacing real variables %i/%i  %20s" % (index + 1, n_of_file, source_file.filename), end="")
            # Replace real declarations with type(rpe_var)
            # Look at each line for REAL variable declarations and replace it with type(rpe_var
            for _index, line in enumerate(module.lines):
                _real_with_precision = re.search(RegexPattern.real_with_precision_declaration, line, re.I)
                if not _real_with_precision:
                    # No real declared in line
                    continue
                # Get the variable name
                var_name = re.search(r'(::|\bFUNCTION\b)\s*\b(\w+)\b', line, re.I).group(2)
                procedure_name = module.line_info[_index].block.name
                # Retrieve the var object
                if re.search(r"\bexternal\s*::", line, re.I):
                    proc_obj = self.vault.get_external_function_by_info(var_name, procedure_name, module.name)
                    # TODO: fix undefined type before this!
                    proc_obj.type = 'rpe_var'
                else:
                    var_obj = self.vault.get_variable_by_info(var_name, procedure_name, module.name)

                # Replace original precision if allowed
                    if var_obj.hash_id not in unchanged_variables_hash:
                        var_obj.type = 'rpe_var'
                        var_found += 1  # TODO: check if this needs to be done with the external functions
                        module.lines[_index] = line.replace(_real_with_precision.group(1), "type(rpe_var)")
                        # Propagate to all equivalent variables (mainly regarding statement functions)
                        for _hash in var_obj.same_as:
                            if _hash not in unchanged_variables_hash:
                                same_var = self.vault.get_variable_from_hash(_hash)
                                same_var.type = 'rpe_var'


    def fix_sources(self):
        """
        Applies a series of fixes to the source files to integrate RPE.

        This includes adjusting parameter declarations, function and subroutine calls,
        read/write statements, interfaces, and pointer assignments to ensure compatibility
        with RPE.
        """
        n_of_modules = len(self.vault.modules)

        # This fixes all modules at a time, execute it just once: Remove indistinguishable  interfaces
        self.fix_interfaces()

        for module in tqdm(self.vault.modules.values(), desc="Fixing modules"):
            if not module.rpe_file:
                continue

            # Fix all RPE variables declared with assignation
            self.fix_parameter_declaration(module)

            # Remove keyword PURE from function declarations
            self.fix_pure_functions(module)

            # Process intrinsic calls
            self.fix_intrinsic_functions(module)

            # Process calls to statement functions
            self.fix_statement_functions(module)

            # Fix calls to type constructor with RPE components
            self.fix_derived_type_constructor(module)

            # Process read and write calls
            self.fix_read_and_write_calls(module)

            # Fix pointer assignations
            self.fix_pointer_assignations(module)

            # Fix operations between rpe-cmplx vars!
            self.fix_complex_operations(module)

            # Fix DATA assignations (they are not allowed on components of rpe_var types)
            self.fix_data_assignations(module)

        self.fix_subprogram_calls()

    def fix_pure_functions(self, module:Module):
        """
        Removes the `pure` attribute from function declarations in a given module.

        Parameters:
            module (Module): The module object containing the lines of source code to modify.
        """
        for _index, line in enumerate(module.lines):
            if re.search(RegexPattern.pure_function_declaration, line, flags=re.IGNORECASE):
                module.lines[_index] = re.sub(RegexPattern.pure_function_declaration, "function ", line,
                                              flags=re.IGNORECASE)

    def fix_parameter_declaration(self, module:Module):
        """
        Adjusts parameter declarations in a module to comply with RPE requirements.

        This includes converting parameter declarations with assignments to use
        the RPE constructor where necessary.

        Parameters:
            module (Module): The module object containing the lines of source code to modify.
        """
        # If there's an assignation whe have to convert everything to an rpe constructor call
        for _index, line in enumerate(module.lines):
            if re.search(RegexPattern.rpe_parameter_declaration, line, flags=re.I):
                arguments = line.split("::")[1]

                # If we split the line from "=" signs -> errors with `RESHAPE` (only when there are
                # keyword arguments, such as source, shape, pad or order)
                assignation = arguments.partition("=")[2].strip()
                content_of_declaration = self._find_kind_of_parameter_declaration(assignation,
                                                                                  module.line_info[_index].block)

                # The argument need to be converted to real
                if not content_of_declaration == "is_a_number":
                    # Take the real part of the rpe expression, to be passed to the RPE constructor
                    assignation_real_part = self.get_assignation_real_part(module.line_info[_index].block, assignation,
                                                                           line,
                                                                           content_of_declaration)
                    # Substituting the assignation with its real part in line
                    line = line.replace(assignation, assignation_real_part)
                    assignation = assignation_real_part

                # Add the rpe constructor to assignation in line
                module.lines[_index] = Inserter.add_rpe_type_constructor(assignation, line, module)
            # There are some variables that are assigned values via the 'data' statement, for which we need a
            # different pattern:
            # elif re.search(RegexPattern.data_statement_assignation, line, flags=re.I):
            #     match = re.search(RegexPattern.data_statement_assignation, line, flags=re.I)
            #     # Check if there are array slices with implied DO-loops
            #     if match.group(1):  # first group is a parenthesis, needed for the implied do-loops
            #         var_name, slices, index_name, limits = \
            #             re.search(RegexPattern.data_statement_loop, match.group(2), re.I).groups()
            #         values = match.group(3)
            #         slices = re.sub(rf"\b{index_name}\b", f"{limits.split(",")[0]}:{limits.split(",")[1]}", slices)
            #         _shape = "shape = shape()"
            #     else:
            #         var_name, values, slices = match.group(2), match.group(3), ""
            #         if "(" in var_name:
            #             slices = f"({"".join(var_name.split("(")[1:])}"
            #             var_name = re.sub(r"\(.*\)", "", var_name)
            #     #arguments = re.search(RegexPattern.data_statement_assignation, line, flags=re.I).group(1)
            #     # assignation = line.split(arguments)[1].strip()  # This is commented because we do not need it for now
            #     # Assignation via `data`` declaration only accepts numbers (no operations, no using other variables),
            #     # so we can assume that the assignation part will be a number. We only need to check if the variable
            #     # is a `rpe_var` type variable or not. First, we get the index of this var in vault.variables:
            #     indx = next((indx_ for indx_, var_ in enumerate(self.vault.variables) if var_.name == var_name), None)
            #     if indx is None:
            #         raise Exception(f"Could not found var {arguments}.")
            #     # Then, by accessing to vault.variables[index] we get the type of variable:
            #     if self.vault.variables[indx].type == 'rpe_var':
            #         if match.group(1):
            #             module.lines[_index] = f"{var_name}{slices} = RESHAPE([{values}], shape = shape({var_name}{slices}))"
            #         else:
            #             module.lines[_index] = f"{line.split(arguments)[0]}{arguments}%val{line.split(arguments)[1]}"

    def get_assignation_real_part(self, procedure: Procedure, argument: str, line: str, type_of_exception: str):
        """
        Extracts the real part of an RPE variable or expression during an assignment.

        Parameters:
            procedure: The procedure containing the assignment.
            argument: The argument being assigned.
            line: The source code line containing the assignment.
            type_of_exception: The type of special handling needed for the assignment
                            (e.g., intrinsic, operation, etc.).

        Returns:
            str: The modified assignment string with the real part extracted.
        """
        # The assignation is made with a simple RPE variable
        if type_of_exception == "rpe_var":

            # Take the real part of the RPE var
            return argument + "%val"

        elif type_of_exception == "has_operation":

            # add %val member to rpe variable among the operands
            return self.get_operation_real_part(argument, procedure)
        elif type_of_exception == 'has_intrinsics':

            # Check if the intrinsic argument is an rpe var, and add the %val where needed
            return self.get_intrinsic_real_part(argument, procedure)

        else:
            raise Error.ExceptionNotManaged("This %s is not managed yet" % type_of_exception)

    def fix_interfaces(self):
        """
        Fixes indistinguishable interfaces by resolving conflicts caused by
        substituting `sp/dp` real types with `rpe_var`.

        This ensures that module procedures are properly updated to match
        the expected interfaces.
        """
        all_interfaces = self.vault.interfaces_dictionary
        interfaces_to_fix = [interface for interface in all_interfaces
                             if len(all_interfaces[interface].key) != len(all_interfaces[interface].subprogram)]
        if interfaces_to_fix:
            for interface in interfaces_to_fix:
                interface = all_interfaces[interface]
                interface_to_remove = [n.name for n in interface.subprogram if n.name not in interface.key.values()]
                for interface_name in interface_to_remove:
                    for index, line in enumerate(interface.module.lines):
                        # Matches the name of the interface
                        match = re.search(r'MODULE PROCEDURE .*(\b%s\b)' % interface_name, line)
                        if match:
                            # Remove the offending module procedure, keeps the rest
                            interface.module.lines[index] = "MODULE PROCEDURE " + \
                                                            ",".join([i.strip() for i in
                                                                      line.split("MODULE PROCEDURE")[1].split(",")
                                                                      if not i.strip() == interface_name])
                            if interface.module.lines[index].strip() == "MODULE PROCEDURE":
                                interface.module.lines[index] = ""
                            break
                    if not match:
                        raise Error.ExceptionNotManaged("An indistinguishable interface was not fixed!")

    def fix_derived_type_constructor(self, module: Module):
        """
        Adjusts calls to derived type constructors in the given module to be compatible with RPE.

        This method ensures that arguments passed to derived type constructors
        match the expected type, performing conversions if necessary.

        Parameters:
            module: The module object containing the lines of source code to modify.
        """
        for line_index, line in enumerate(module.lines):
            called_derived_type = self._call_to_derived_type_constructor(line, module, line_index)
            if called_derived_type and not called_derived_type.is_external:
                # Find call to type constructor
                constructor_call = BasicFunctions.close_brackets(
                    line[re.search(r'\b%s\b' % called_derived_type.name, line, re.I).start():])
                called_arguments = CallManager.find_call_arguments(constructor_call)
                if not called_arguments:
                    continue

                fixed_constructor_call = constructor_call
                for argument_index, argument in enumerate(called_arguments):
                    argument_type = Getter.get_type_of_contents(argument, module.line_info[line_index].block,
                                                                self.vault)
                    dummy_argument = called_derived_type.get_member_by_position(argument_index)
                    if not dummy_argument:
                        raise AssertionError("Variable not found in position: %i" % argument_index)
                    if VariablePrecision.type_are_equivalent(argument_type, dummy_argument.type):
                        continue
                    elif argument_type in VariablePrecision.real_id and dummy_argument.type == "rpe_var":
                        fixed_constructor_call = Inserter.add_rpe_to_argument(argument, fixed_constructor_call, module)
                    else:
                        raise AssertionError("Types do not coincide and the case is not considered %s %s" % (
                            argument_type, dummy_argument.type))
                module.lines[line_index] = line.replace(constructor_call, fixed_constructor_call)

    def _fix_read_calls(self, module: Module):
        """
        Adapt Fortran READ statements to support RPE variables.

        Replace arguments of type rpe_var with their underlying value
        accessed through the %val attribute. Handles individual arguments
        and arguments within implied-DO loops.

        Parameters:
            module (Module): Module containing the source code to modify.

        Returns:
            None: The module's source code is modified in place.
        """
        for line_index, line in enumerate(module.lines):
            matches = re.search(RegexPattern.call_to_read, BasicFunctions.remove_if_condition(line), re.I)
            if matches:
                read_call = BasicFunctions.close_brackets(matches.groups()[0])
                # Remove the read call
                read_arguments = BasicFunctions.remove_if_condition(line)[matches.start(1):].replace(read_call, "")
                # Continue just if arguments follow the call
                if not read_arguments:
                    continue
                replacement = read_arguments.replace(" ", "")
                # Add parenthesis because the read() doesn't use them
                arguments = CallManager.find_call_arguments("(" + replacement + ")")

                # Further separate arguments. Used in case of loops READ(inum,*) ( tpifl (jfl), jfl=1, jpnrstflo)
                list_arguments = []
                index_to_remove = []
                for argument_index, argument in enumerate(arguments):
                    if BasicFunctions.is_all_inside_parenthesis(argument):
                        index_to_remove.append(argument_index)
                        argument = CallManager.find_call_arguments(argument)
                        list_arguments.extend(argument)
                # Remove the original argument
                for i in index_to_remove[::-1]:
                    del arguments[i]
                # Add the split argument
                arguments.extend([i for i in list_arguments])

                # Check the argument type and replace just if is an rpe
                for argument_index, argument in enumerate(arguments):
                    argument_type = Getter.get_type_of_contents(argument, procedure=module.line_info[line_index].block,
                                                                vault=self.vault)
                    if argument_type == "rpe_var":
                        replacement = Inserter.replace_variable_exact_match(argument, argument + "%val", replacement)

                # Rebuilt the line
                # self.lines[line_index] = read_call + " " + read_arguments
                module.lines[line_index] = line.replace(read_arguments, replacement)

    def _fix_write_calls(self, module: Module):
        """
        Adapt Fortran WRITE statements to support RPE variables.

        Convert arguments of type rpe_var to native real values using
        the REAL intrinsic. Handles individual arguments, array
        constructors and arguments within implied-DO loops.

        Parameters:
            module (Module): Module containing the source code to modify.

        Returns:
            None: The module's source code is modified in place.
        """
        for l_index, line in enumerate(module.lines):
            write_statement = re.search(RegexPattern.call_to_function_name % "write", BasicFunctions.remove_spaces(line), re.I)
            if write_statement:
                wc = BasicFunctions.close_brackets(line[write_statement.start():])
                # Separate write statement from arguments
                split_index = line.index(wc) + len(wc)
                write_statement, arguments = line[:split_index], line[split_index:]
                if not arguments.strip():
                    # There is no argument to fix
                    continue
                # Transform the string in a list of arguments
                arguments = CallManager.find_call_arguments("(" + arguments + ")")

                for argument_index, argument in enumerate(arguments):
                    # if write statement contains unnecessary comma, an empty argument will be considered for the write statement
                    if not argument.strip():
                        continue
                    # Prepare array for possible match
                    hardcoded_array = []
                    if NatureDeterminer.is_hardcoded_array(argument, hardcoded_array):
                        subst = False
                        for el_index, el in enumerate(hardcoded_array):
                            argument_type = Getter.get_type_of_contents(el, module.line_info[l_index].block, self.vault)
                            if argument_type == "rpe_var":
                                subst = True
                                hardcoded_array[el_index] = "real( %s )" % el
                        if subst:
                            arguments[argument_index] = "(/ " + ", ".join(hardcoded_array) + " /)"
                    elif re.match(r"\(", argument):
                        # For calls like  WRITE(numout,9402) (ilci(ji,jj),ilcj(ji,jj),ji=il1,il2)
                        array_elements = CallManager.find_call_arguments(argument)
                        for el_index, el in enumerate(array_elements):
                            argument_type = Getter.get_type_of_contents(el, module.line_info[l_index].block, self.vault)
                            if argument_type == "rpe_var":
                                array_elements[el_index] = "real( %s )" % el
                        arguments[argument_index] = "( " + ", ".join(array_elements) + " )"
                    else:
                        if argument in SourceManager.allowed_externals:
                            continue
                        try:
                            argument_type = Getter.get_type_of_contents(argument, module.line_info[l_index].block,
                                                                        self.vault)
                        except Error.DerivedTypeNotFound:
                            continue  #TODO (this is a workaround, it has happened once so far)
                        if argument_type == "rpe_var":
                            arguments[argument_index] = "real( %s )" % argument
                module.lines[l_index] = write_statement + " " + ", ".join(arguments)

    def fix_read_and_write_calls(self, module: Module):
        """
        Adjusts read and write calls in a module to handle RPE variables correctly.

        Parameters:
            module (Module): The module object containing the lines of source code to modify.
        """
        self._fix_read_calls(module)
        self._fix_write_calls(module)

    def fix_pointer_assignations(self, module: Module):
        """
        Adjusts pointer assignments in the given module to be compatible with RPE variables.

        This method ensures that assignments between pointers and targets of
        different types (e.g., `rpe_var` and standard types) are handled correctly.

        Parameters:
            module (Module): The module object containing the lines of source code to modify.
        """
        for line_index, line in enumerate(module.lines):
            #TODO: The new timing function uses some pointing structures that are difficult to handle. For now we will just ignore it.
            # However this error clause is probably too broad.
            if not re.search(r"=>", line): continue  # Ignore lines with no pointer associations
            line_split = Getter.get_individual_pointers(line)
            for item in line_split:
                try:
                    assignation = Getter.get_pointer_assignment(item, self.vault, module.line_info[line_index].block)
                except Error.VariableNotFound as err:
                    logger.error(err)
                    assignation = None
                if assignation:
                    ptr, target = assignation[0]
                    if 'rpe_var' in [ptr.type, target.type] and ptr.type != target.type:
                        module.lines[line_index] = line.replace(target.name, "%s%%val" % target.name)
                        raise Error.ExceptionNotManaged("Why is this happening? Are dependency propagated correctly?")
    
    def fix_complex_operations(self, module:Module):
        """
        Adapt operations involving both complex and RPE variables.

        Identify operations containing operands of type complex and rpe_var,
        and replace the RPE operands with their underlying real values
        accessed through the %val attribute.

        Declaration lines, DO loops, namelist declarations, I/O statements
        and array constructor assignments are excluded from the analysis.

        Parameters:
            module (Module): Module containing the source code to modify.

        Returns:
            None: The module's source code is modified in place.
        """
        for _line_index, _line_info in enumerate(module.line_info):
            line = _line_info.line
            # Make sure its not a declaration line, do loop, namelist declaration...:
            if "::" in line or re.match(r"\s*(do|namelist|write|read|print)\b", _line_info.line, re.I):
                continue

            # We need to "clean" the line so we are able to detect operations
            if re.search(r"^\s*(.*)\s*=\s*(.*)", _line_info.line, re.I):
                line = re.search(r"^\s*(.*)\s*=\s*(.*)", _line_info.line, re.I).group(2).strip()
                if re.match(r"(^\s*\(\/|\/\)\s*$)", line):  # Array assignations of the type a = (/1, 2/) are considered operations! #TODO this should be fixed?
                    continue
            
            # Find if the line contains operations:
            operands_list = []
            if not NatureDeterminer.has_operations(line, operands_list):
                continue
            # Make it a set so we dont substitute a variable twice with re.sub
            operands_list = list(set(operands_list))

            # Now we need to obtain the types of the variables of the operations:
            types = []
            for operand in operands_list:
                try:
                    _type = Getter.get_type_of_contents(operand, _line_info.block, self.vault)
                    types.append(_type)
                except Exception:
                    types.append(None)

            # We only need fixing if an operatiosn contains both rpe_vars and complex_vars
            if "complex" not in types or "rpe_var" not in types:
                continue

            # Get the index of the rpe_vars
            indexes_to_fix = [i for i, _type in enumerate(types) if _type == "rpe_var"]
            new_line = line
            for i in indexes_to_fix:
                new_line = re.sub(operands_list[i], f"{operands_list[i]}%val", new_line, flags=re.I)

            # Finally, substitute the fixed line in the original line:
            module.lines[_line_index] = Inserter.replace_variable_exact_match(line, new_line, _line_info.line)


    def fix_data_assignations(self, module: Module):
        """
        DATA assignations cannot be used to assign value to variables of rpe_var derived type, since
        this type of assignations are used to initialise variables, and variables of type rpe_var are
        already initialised in the declaration (due to how rpe_var type is defined). This function uses
        a simple workaround to fix this issue: adds a temporary variable for every variable that uses
        DATA assignations.

        Parameters:
            module (Module): The module object containing the lines of source code to modify.
        """

        # First we gather the names of the variables that have DATA assignations and update the variable
        # name from `var_name` to `var_name_tmp`
        rpe_data_variables = []
        non_rpe_data_variables = []
        declaration_index = {}
        for _index, line in enumerate(module.lines):
            match = re.search(RegexPattern.data_statement_assignation, line, flags=re.I)
            if match:
                if match.group(1):  # first group is a parenthesis, needed for the implied do-loops
                    var_name = re.search(RegexPattern.data_statement_loop, match.group(2), re.I).group(1)
                else:
                    var_name = match.group(2).split("(")[0]
                if var_name in non_rpe_data_variables:
                    continue
                # Check if variable is rpe_var, if so, ubstitute old name with new name
                indx = next((indx_ for indx_, var_ in enumerate(self.vault.variables) if var_.name == var_name), None) 
                if indx is None:
                    raise Exception(f"Could not found var {var_name}.")
                elif self.vault.variables[indx].type == "rpe_var":
                    module.lines[_index] = re.sub(rf"\b{var_name}\b", f"{var_name}_tmp", line)
                    # Add variable to list
                    if self.vault.variables[indx] not in rpe_data_variables:
                        rpe_data_variables.append(self.vault.variables[indx])
                else:
                    non_rpe_data_variables.append(var_name)
            else:
                declaration_match = re.search(r"type\s*\(\s*rpe_var\s*\).*dimension.*::\s*\b(\w+)\b", line, re.I)
                if declaration_match:
                    declaration_index[declaration_match.group(1)] = _index

        # Now we need to handle adding the new temp variable declaration, and modify the assignation
        for var in rpe_data_variables:
            # We need to add a new variable declaration in this same line
            line_index = declaration_index[var.name]
            module.lines[line_index] += f"\n{var.declaration.split('::')[0]} :: {var.name}_tmp"

        #TODO: we still need to do the assignment var = var_tmp at some point. In a fortran module we cannot have
        # standalone executable statements at the module level (outside of a procedure or an initialization expression),
        # so we should do this inside a subroutine, maybe in `assign_sbits`?
    
    def fix_statement_functions(self, module: Module):
        """
        Adjusts calls to statement functions in the given module to handle RPE variables.

        This involves identifying intrinsic function calls, determining whether
        their arguments are RPE variables, and applying the appropriate transformations
        to ensure compatibility.

        Parameters:
            module (Module): The module object containing the lines of source code to modify.
        """
        for subpr in module.subprogram:
            if not isinstance(subpr, Subprogram.Function) or not subpr.statement_function:
                continue
            # Now these will be statement functions. But we only need the ones that are reals
            if subpr.type not in VariablePrecision.lookup_table:
                continue
            # Now we have the ones that might need fixing for rpe variables.
            # TODO: it might be that the result is of type integer but the arguments are reals, no?
            for _indx, line in enumerate(module.lines[subpr.start_end[0]:], start=subpr.start_end[0]):
                if re.match(rf"\s*{subpr.name}\s*\(", line, re.I):
                    # Fix arguments of type rpe_var
                    vars_to_fix = [var for var in subpr.dummy_arguments if var.type == "rpe_var"]
                    for var in vars_to_fix:
                        str_to_fix = "".join(line.split("=")[1:])
                        fixed_str = re.sub(rf"\b{var.name}\b", f"{var.name}%val", str_to_fix, flags=re.I)
                        # Now substitute it in "line"
                        line = f"{line.split('=')[0]}={fixed_str}"
                    module.lines[_indx] = line
                    break

    
    def _fix_real_casts(self, line_info: Module.LineInfo, wp_specifier: str=None):
        """
        Adapt Fortran REAL casts to support RPE variables.

        Replace operands of type rpe_var with their underlying real values
        accessed through the %val attribute. If a working precision
        specifier is provided, add it to REAL casts that do not already
        have a KIND argument.

        Parameters:
            line_info (LineInfo): Source code line and its associated
                procedure context.
            wp_specifier (str, optional): Working precision specifier to
                use when no KIND argument is present. Defaults to None.

        Returns:
            str: Modified source code line containing the adapted REAL casts.
        """
        line = line_info.line
        pattern = re.compile(r"\breal\s*\(", re.I)
        start_indexes = [m.start() for m in pattern.finditer(MaskCreator.mask_literal(line))]
        i = 0 # some start indexes are updated during the loop. this could be fixed by modifying
              # the replace variable exact match function also, because sometimes this function
              # substitutes two appearances at once. #TODO
        while i < len(start_indexes):
            start = start_indexes[-i-1]
            # we just handle a call at a time
            function_call = BasicFunctions.close_brackets(line[start:])
            new_function_call = function_call
            _, real_arguments = NatureDeterminer.is_cast(function_call, True)
            if len(real_arguments) > 1:
                argument, kind_specifier = real_arguments
            else:
                argument, kind_specifier = real_arguments[0], None
            
            if Getter.get_type_of_contents(argument, line_info.block, self.vault) == "rpe_var":
                operands = []
                if NatureDeterminer.has_operations(argument, operands):
                    argument_list = operands
                else:
                    argument_list = [argument]

                rpe_arguments_list = [rpe_arg for rpe_arg in argument_list if Getter.get_type_of_contents(rpe_arg, line_info.block, self.vault) == "rpe_var"]
                ordered_argument_list = sorted(argument_list, key=len, reverse=True)
                placeholder_dict = {}
                for arg in ordered_argument_list:
                    modified_arg = arg
                    if arg in rpe_arguments_list:
                        modified_arg = f"{arg}%val"
                    placeholder = MaskCreator._key_gen(modified_arg, placeholder_dict)
                    placeholder_dict[placeholder] = modified_arg
                    new_function_call = Inserter.replace_variable_exact_match(arg, placeholder, new_function_call)
                    argument = Inserter.replace_variable_exact_match(arg, placeholder, argument)
                argument = MaskCreator.unmask_from_dict(argument, placeholder_dict)
                new_function_call = MaskCreator.unmask_from_dict(new_function_call, placeholder_dict)
            # If no specifier is used, we should add one
            if kind_specifier is None and wp_specifier:
                new_function_call = Inserter.replace_variable_exact_match(argument, f"{argument}, KIND={wp_specifier}", new_function_call)
            
            line = Inserter.replace_variable_exact_match(function_call, new_function_call, line)
            start_indexes = [m.start() for m in pattern.finditer(MaskCreator.mask_literal(line))]
            i = i+1
        return line

    
    def _fix_same_kind_calls(self, function_name: str, line_info: Module.LineInfo, vault: Vault):
        """
        Adapt function calls that require arguments of the same kind.

        Compare the types of the first two arguments and, when necessary,
        introduce explicit conversions to ensure type and precision
        compatibility. If either argument is of type rpe_var, convert
        the other argument to rpe_var. Otherwise, convert the second
        argument to the type of the first.

        Parameters:
            function_name (str): Name of the function to adapt.
            line_info (LineInfo): Source code line and its associated
                procedure context.
            vault (Vault): Vault containing metadata about the source code.

        Returns:
            str: Modified source code line containing the adapted
                function calls.
        """
        line = line_info.line
        pattern = re.compile(rf"{function_name}\s*\(", re.I)
        start_indexes = [m.start() for m in pattern.finditer(line)]
        for start in reversed(start_indexes):
            # we just handle a call at a time
            function_call = BasicFunctions.close_brackets(line[start:])
            args = CallManager.find_call_arguments(function_call)
            A, B = args[:2]
            A_type = Getter.get_type_of_contents(A, line_info.block, vault)
            B_type = Getter.get_type_of_contents(B, line_info.block, vault)

            if A_type == B_type or (A_type not in VariablePrecision.lookup_table and B_type not in VariablePrecision.lookup_table):
                continue

            if A_type == "rpe_var":
                new_call = Inserter.add_rpe_to_argument(B, function_call, line_info.block.module)
            elif B_type == "rpe_var":
                new_call = Inserter.add_rpe_to_argument(A, function_call, line_info.block.module)
            else:
                new_call = Inserter.add_real_to_argument(B, function_call, A_type)
            
            line = Inserter.replace_variable_exact_match(function_call, new_call, line)
        return line
        

    def fix_intrinsic_functions(self, module: Module):
        """
        Adjusts calls to intrinsic functions in the given module to handle RPE variables.

        This involves identifying intrinsic function calls, determining whether
        their arguments are RPE variables, and applying the appropriate transformations
        to ensure compatibility.

        Parameters:
            module (Module): The module object containing the lines of source code to modify.
        """
        # Get precision specifier for working precision:
        specifier = self._get_precision_specifier(module=module)
        # Fix all the intrinsics function that are not overloaded in the RPE library
        for _index, _line_info in enumerate(module.line_info):
            _line = _line_info.line

            # No need to fix intrinsics in declaration, they have already been fixed
            if re.search(RegexPattern.variable_declaration, _line, re.I) or NatureDeterminer.is_function_declaration_statement(_line):
                continue
            # Cycle through the matches, that can be more than one in a line
            replacements = []
            pieces_to_replace = []

            # We first look for real casts:
            _line = self._fix_real_casts(_line_info, specifier)

            # Mask literals to avoid false positive
            mask_line = MaskCreator.mask_literal(_line)

            # Look for match indexes
            matches_start_list = [i.start(1) for i in re.finditer(RegexPattern.call_to_function, mask_line, re.I)
                                  if i.group(1).lower() in list_of_intrinsics_2fix
                                     and i.group(1).lower() not in list_of_same_kind_intrinsics
                                     and not re.search(rf"%{i.group(1)}\b", mask_line, re.I)]

            for start in matches_start_list[::-1]:
                # Save the piece that need change
                pieces_to_replace.append(_line[start:].strip())

                # Current index
                i_match = len(pieces_to_replace) - 1
                # Get intrinsic call
                pieces_to_replace[i_match] = BasicFunctions.close_brackets(pieces_to_replace[i_match])
                replacements.append(pieces_to_replace[i_match])

                _line = _line[:start] + _line[start:].replace(pieces_to_replace[i_match],
                                                              "ALREADY_FIXED_" + str(i_match))
                # Split the calls argument
                arguments = CallManager.find_call_arguments(pieces_to_replace[i_match])
                arguments_info = {_arg : (NatureDeterminer.is_a_number(_arg),
                                         Getter.get_type_of_contents(_arg, module.line_info[_index].block, self.vault)) for _arg in arguments
                                         if "ALREADY_FIXED" not in _arg}
                # Sometimes real casts are already applied, so we should avoid modifying them
                if (any(value[1] == "kind_specifier" for value in arguments_info.values()) and
                    all(value[1] != "rpe_var" for value in arguments_info.values())):
                    continue
                for arg in arguments:
                    if arg.count("ALREADY_FIXED_"):
                        # We need to check that, even if this argument is fixed, the other ones are real numbers that need fixing
                        # If there is a rpe_var(number, -1) in replacement i_match-1, this one will need one too
                        if re.match(r"ALREADY_FIXED_\d+", arg) and re.search(r"rpe_var\(.*, -1\)", replacements[i_match-1], re.I):
                            # If this match corresponds to a higher level fix than the previous one (like, when we have `MIN(MAX(var1, 0_JPRB), 1_JPRB)`:
                            # We check if the other arguments are numbers
                            number_indexes = [_i for _i, _arg in enumerate(arguments) if "ALREADY_FIXED" not in _arg and
                                              arguments_info[_arg][1] in ["wp", "dp", "sp"]]
                            if number_indexes:
                                for indx in number_indexes:
                                    replacements[i_match] = Inserter.add_rpe_var_to_argument(arguments[indx], replacements[i_match])
                            continue

                        elif re.match(r"ALREADY_FIXED_\d+$", arg):
                            # If its a regular fixed variable just continue
                            continue
                        split_elements = []
                        src = []
                        if NatureDeterminer.has_implied_loop(arg, src):
                            arguments.extend(src)
                            arguments_info = {_arg : (NatureDeterminer.is_a_number(_arg),
                                                                     Getter.get_type_of_contents(_arg, module.line_info[_index].block, self.vault)) for _arg in arguments
                                                                     if "ALREADY_FIXED" not in _arg}
                            continue

                        if NatureDeterminer.has_operations(arg, split_elements):
                            # Split elements, removing the arguments already fixed, adding the others to the loop
                            arguments.extend([el for el in split_elements if not el.count("ALREADY_FIXED_")])
                            arguments_info = {_arg : (NatureDeterminer.is_a_number(_arg),
                                         Getter.get_type_of_contents(_arg, module.line_info[_index].block, self.vault)) for _arg in arguments
                                         if "ALREADY_FIXED" not in _arg}
                            continue
                        if NatureDeterminer.is_logical_comparison(arg):
                            # For example: mask = iszij1 == ALREADY_FIXED_0
                            continue
                        try:
                            # Case in which an intrinsic is used as indexing of an array
                            Getter.get_variable(arg, module.line_info[_index].block, self.vault)
                        except Error.VariableNotFound:
                            continue
                            # raise Error.ExceptionNotManaged("Check this intrinsic please")

                    argument_type = Getter.get_type_of_contents(arg, module.line_info[_index].block, self.vault)
                    if argument_type not in ['rpe_var', 'kind_specifier'] and not NatureDeterminer.is_cast(arg)[0]:
                        continue

                    uncast_arg = arg
                    if NatureDeterminer.is_cast(arg)[0]:
                        # If the variable without cast is not rpe_var we don't have to do anything:
                        uncast_arg, _kind_spec = NatureDeterminer.is_cast(arg, True)[1]
                        if Getter.get_type_of_contents(uncast_arg, module.line_info[_index].block, self.vault) != "rpe_var":
                            continue

                    if argument_type == 'kind_specifier':
                        # TODO: testing!!! seguramente burrada bat izango daaaa
                        specifier = re.search(r"^\s*kind\s*=\s*(\w+)", arg, re.I).group(1)
                        if specifier not in VariablePrecision.lookup_table:
                            continue
                            #modified_arg = re.sub(rf"\b{re.escape(specifier)}\b", VariablePrecision.real_id["wp"], arg)
                            #replacements[i_match] = re.sub(rf"\b{re.escape(arg)}\b", modified_arg, replacements[i_match])
                        continue

                    if re.match(RegexPattern.variable, arg) or uncast_arg != arg:
                        replacements[i_match] = Inserter.add_val_to_argument(uncast_arg, replacements[i_match])
                        continue

                    if any(value[1] == "kind_specifier" for value in arguments_info.values()):
                        # Use the value of the kind-specifier
                        specifier = next( (key.split("=", 1)[-1].strip() for key, value in arguments_info.items()
                                            if value[1] == "kind_specifier"), None)

                    if specifier is None:
                        # If real variables/arguments from intrinsic calls dont have a kind specifier, we should add one.
                        # If there is no kind specifier in the actual module, we should add one, by importing the module. Here
                        # we just add the needed module to the module.additional_precision_module part:
                        specifier = VariablePrecision.working_precision_specifiers[0]
                        module.additional_precision_module = self.vault.precision_modules[specifier][0].name
                    replacements[i_match] = Inserter.add_real_to_argument(arg, replacements[i_match], precision=specifier)

            for i_match, (piece_to_replace, replacement) in reversed(
                    list(enumerate(zip(pieces_to_replace, replacements)))):
                # Starting from the end, and substituting just first match we avoid re-substituting matches
                _line = _line.replace("ALREADY_FIXED_" + str(i_match), replacement, 1)
            module.lines[_index] = _line

            # Handle merge, sign... calls separately
            for intrinsic in list_of_same_kind_intrinsics:
                if re.search(rf"\b{intrinsic}\s*\(", _line, re.I):
                    module.lines[_index] = self._fix_same_kind_calls(intrinsic, _line_info, self.vault)

    
    def _get_precision_specifier(self, module: Module):
        """
        Identify the working precision specifier used within a module.

        Search for known working precision specifiers among the declared,
        imported and accessible variables of the module and its subprograms.

        Parameters:
            module (Module): Module in which to search for the working precision specifier.
        Returns:
            str or None: First matching working precision specifier,
                or None if no known specifier is found.
        """
        # We need to check among all used variables in the module and find which precision identifier
        # is used for 'precision'
        accessible_vars = module.main.accessible_var.keys()
        module_main_variables = [var.name for var in module.main.variables]
        module_variables = [var.name for var in module.variables]
        use_only_variables = [var.name for var in module.use_only]
        subprogram_variables = []
        for subpr in module.subprogram:
            if hasattr(subpr, "accessible_var"):
                subprogram_variables += (subpr.accessible_var.keys() + 
                                         [var.name for var in subpr.use_only_variables] +
                                         [var.name for var in subpr.variables]
                                        )
        
        for specifier in VariablePrecision.working_precision_specifiers:
            # do it for accessible_var too! in main"
            if specifier in CaseInsensitiveUtils.CaseInsensitiveSet(accessible_vars + module_main_variables +
                                                                    module_variables + use_only_variables + subprogram_variables):
                return specifier
        return None 

    def _fix_external_call(self, external_call: 'CallManager.SubprogramCall', line: str):
        """
        Adapt arguments of external procedure calls to support RPE variables.

        Convert expressions of type rpe_var to double precision using
        explicit REAL casts, and replace individual RPE variables with
        their underlying real values accessed through the %val attribute.

        Parameters:
            external_call: External procedure call object containing
                information about the called arguments.
            line (str): Source code line containing the external call.

        Returns:
            str: Modified procedure call with adapted arguments and
                any surrounding IF condition removed.
        """
        temporal_call = BasicFunctions.remove_if_condition(line)

        called_arguments = external_call.arguments
        # In case the procedure is not found, consider it external
        for argument in called_arguments:
            if argument.type == "rpe_var":
                # If it is not a single variable a cast is safe, it must be intent IN
                if NatureDeterminer.has_operations(argument.name):
                    temporal_call = Inserter.add_real_to_argument(argument.name, temporal_call,
                                                                  VariablePrecision.real_id["dp"])
                else:
                    # Here we add the real member of the RPE type
                    temporal_call = Inserter.add_rpe_real_member_to_argument(argument.name, temporal_call)
        return temporal_call.strip()

    def _fix_arguments(self, subprogram_call: 'CallManager.SubprogramCall'):
        """
        Resolve precision and type inconsistencies between actual and
        dummy arguments in a subprogram call.

        Adapt arguments using RPE constructors, REAL casts or the %val
        attribute, depending on their types, intents and pointer attributes.
        External procedure calls are handled separately.

        Preserve the original interface name when the call is made
        through a generic interface rather than a specific subprogram.

        Parameters:
            subprogram_call: Subprogram call object containing information
                about the called procedure, actual and dummy arguments,
                and associated source code line.

        Returns:
            None: The module's source code is modified in place.

        Raises:
            ExceptionNotManaged: If an argument type inconsistency requires
                the introduction of temporary variables.
        """
        original_line = subprogram_call.line_info.line
        called_arguments = CallManager.find_call_arguments(subprogram_call.call)
        if not subprogram_call.subprogram.is_external:
            for index, (called_arg, arg, dummy_a) in enumerate(zip(called_arguments, subprogram_call.arguments, subprogram_call.dummy_arguments)):

                # This argument is not a real, don't need to check
                if arg.type not in list(VariablePrecision.real_id.values()) + ['rpe_var']:
                    continue

                # This argument is coherent
                if VariablePrecision.type_are_equivalent(arg.type, dummy_a.type):
                    continue

                # Inconsistency between used argument and what the call expects
                if dummy_a.intent == "in":
                    if dummy_a.type == "rpe_var" and arg.type in VariablePrecision.real_id:
                        called_arguments[index] = Inserter.add_rpe_to_argument(arg.name, called_arg, subprogram_call.subprogram.module,
                                                                               dummy_a.is_pointer)
                    elif dummy_a.type in VariablePrecision.real_id and arg.type == "rpe_var":
                        if dummy_a.is_pointer and arg.variable.is_pointer:
                            print('call %s', subprogram_call.call)
                            # raise Error.ExceptionNotManaged("This dependency should have been be considered")
                        # %val member is dp by def, so we can use the val member only if the dummy is dp
                        if arg.variable is not None and not dummy_a.type == VariablePrecision.real_id['sp']:
                            called_arguments[index] = Inserter.add_val_to_argument(arg.name, called_arg)
                        # In all other cases, a cast is the only solution
                        else:
                            called_arguments[index] = Inserter.add_real_to_argument(arg.name, called_arguments[index],
                                                                                    VariablePrecision.real_id['dp'])
                # The value of the argument can be modified by the call, if its an rpe pass the val
                else:
                    if arg.type == "rpe_var" and dummy_a.type in VariablePrecision.real_id:
                        called_arguments[index] = Inserter.add_val_to_argument(arg.name, called_arg)
                    else:
                        raise Error.ExceptionNotManaged("Here we should use temporal variables")
            # Create the new call

            # Initialize fixed_call_name with the default value
            fixed_call_name = subprogram_call.name

            # TODO: The following section was only needed to fix a bug with a subprogram_call with a function glob_sum
            # which was replacing the interface call with the call to the matching function instead.
            # Handle the edge case in which the call used the interface name and it differs from the subprogram_call
            # Check if the subprogram has an interface and if the interface name is different from the subprogram call name
            has_interface = subprogram_call.subprogram.interface is not None
            interface_name_differs = has_interface and subprogram_call.subprogram.interface.name != subprogram_call.name

            if has_interface:
                interface_name = subprogram_call.subprogram.interface.name
                if interface_name_differs:
                    # Check if the interface name is present in the original line (case insensitive)
                    interface_in_line = re.search(r'\b' + re.escape(interface_name) + r'\b', original_line, re.IGNORECASE) is not None
                    if interface_in_line:
                        fixed_call_name = interface_name

            fixed_call = f"{fixed_call_name}({', '.join(called_arguments)})"
        else:
            fixed_call = self._fix_external_call(subprogram_call, subprogram_call.call)

        if isinstance(subprogram_call.subprogram, Subprogram.SubRoutine): fixed_call = f" {fixed_call}"

        # Nothing needed to be fixed
        if subprogram_call.call == fixed_call:
            return
        module = subprogram_call.block.module
        index = subprogram_call.line_info.line_number
        module.lines[index] = original_line.replace(subprogram_call.call, fixed_call)

    def fix_subprogram_calls(self):
        """
        Ensures consistency between subprogram calls and their arguments.

        This includes adjusting arguments passed to subprograms based on their
        expected types and modifying the calls as needed.
        """
        # Check if call and arguments are coherent, fix where not
        for subprogram_calls in self.vault.dictionary_of_calls.values():
            for call in subprogram_calls:
                # Refresh arguments, that may have changed type due to previous fixes
                call.update_actual_arguments(self.vault)
                self._fix_arguments(call)

    def _find_kind_of_parameter_declaration(self, argument: str, procedure: Procedure):
        """
        Classify a parameter initialization expression to determine
        the appropriate RPE transformation.

        Distinguish between numerical values, array constructors,
        intrinsic function calls, arithmetic operations, RPE variables
        and expressions that have already been adapted.

        Parameters:
            argument (str): Initialization expression of the parameter
                declaration to classify.
            procedure (Procedure): Procedure context used to determine
                the type of the expression.

        Returns:
            str: Classification of the expression, corresponding to one
                of the following values:

                - 'is_a_number': Numerical value or array constructor.
                - 'already_fixed': Expression containing an RPE constructor.
                - 'has_intrinsics': Expression containing intrinsic functions.
                - 'has_operation': Expression containing arithmetic operations.
                - 'rpe_var': Expression assumed to require access to the
                underlying real value through the %val attribute.
        """
        # These are real, but need some manipulation before adding the RPE constructor
        if re.search(r"\(/|\[|= *\[.*\]|\breshape\s*\(\s*\[", argument, re.I):
            type_of_exception = "is_a_number"
        elif argument.count("rpe_var("):
            type_of_exception = "already_fixed"
        else:
            # Get the type of content
            content_type = Getter.get_type_of_contents(argument, procedure, self.vault)

            # Check for intrinsic first: they return a real, but their argument need to be fixed if its an RPE
            if NatureDeterminer.has_intrinsics(argument):
                type_of_exception = 'has_intrinsics'
            # If it doesn't have intrinsic and is real or integer, then is a number: just add and RPE constructor
            elif content_type in list(VariablePrecision.real_id) + ['integer']:
                return "is_a_number"
            # Need to split operand, find rpe_variable and take their real part
            elif NatureDeterminer.has_operations(argument):
                type_of_exception = 'has_operation'
            # Just a %val will be added
            else:  # TODO: there should be an `else: type_of_exception = None` at some point!
                type_of_exception = "rpe_var"

        if not type_of_exception:
            print(argument)
            print(Error.ExceptionNotManaged("Unknown type of parameter declaration"))
            pass
            # raise Error.ExceptionNotManaged("Unknown type of parameter declaration")
        return type_of_exception

    def get_operation_real_part(self, argument: str, procedure: Procedure):
        """
        Extracts the real parts of RPE variables involved in an operation.

        This method processes operations containing RPE variables and ensures
        that their real parts are correctly referenced.

        Parameters:
            argument (str): The expression containing the operation.
            procedure (Procedure): The procedure where the operation is defined.

        Returns:
            str: The operation with the real parts of RPE variables substituted.
        """
        # Get the elements in operation
        split_elements = []
        NatureDeterminer.has_operations(argument, split_elements)
        argument_real_part = argument
        for element in split_elements:
            # If is an RPE get the real part
            element = element.strip()

            if Getter.get_type_of_contents(element, procedure, self.vault) == 'rpe_var':
                element_real_part = " %s%%val " % element
            # In case of intrinsic we need to fix the argument, because it has to be real
            elif NatureDeterminer.has_intrinsics(element):
                element_real_part = self.get_intrinsic_real_part(element, procedure)
            else:
                continue
            argument_real_part = Inserter.replace_variable_exact_match(element, element_real_part,
                                                                       argument_real_part)
        return argument_real_part

    def get_intrinsic_real_part(self, string: str, procedure: Procedure):
        """
        Adjusts the arguments of intrinsic function calls to handle RPE variables.

        This method ensures that RPE variables used as arguments in intrinsic
        functions have their real parts correctly referenced.

        Parameters:
            string: The intrinsic function call as a string.
            procedure: The procedure where the function call is defined.

        Returns:
            str: The modified function call with the real parts of RPE variables substituted.
        """
        # We need to fix ALL intrinsic, because their overload is not available at declaration time
        intrinsic_argument = MaskCreator.mask_intrinsics(string)
        rpe_element = []
        for arg in intrinsic_argument:
            if Getter.get_type_of_contents(arg, procedure, self.vault) == 'rpe_var':
                # Get the real part of the RPE variable
                split_elements = []
                if NatureDeterminer.has_operations(arg, split_elements):
                    # List rpe element involved in the operation
                    rpe_element.extend([el for el in split_elements if
                                        Getter.get_type_of_contents(el, procedure, self.vault) == "rpe_var"])

                else:
                    rpe_element.append(arg)
        for el in rpe_element:
            string = Inserter.replace_variable_exact_match(el, el + "%val", string)
        return string

    def _call_to_derived_type_constructor(self, line: str, module: Module, line_index: int):
        """
        Identify a derived type constructor call within a Fortran source
        code line.

        Search for matching derived types in the vault and validate the
        number of arguments and keyword names against their members.
        Distinguish constructor calls from array references and exclude
        real variable declarations.

        Parameters:
            line (str): Source code line to analyse.
            module (Module): Module containing the source code line.
            line_index (int): Index of the line within the module, used
                to determine the corresponding procedure context.

        Returns:
            DerivedType or None: Derived type associated with the
                identified constructor call, or None if no valid
                constructor call is found.
        """
        line = MaskCreator.remove_literals(line)
        matches = re.finditer(RegexPattern.assignation_to_DT, line, flags=re.I)
        # Reject of the line matches a real declaration
        if not matches or re.search(RegexPattern.real_with_precision_declaration, line, re.I):
            return None

        for _indx, m in enumerate(matches):
            fun_name = m.groups()[0]
            # Look for the derived type in vault
            derived_type = self.vault.get_derived_type_constructor(fun_name)
            if not derived_type:
                continue
            # We need to check that it is actually a constructor call, and not a function/interface call.
            # For that, we need to check for matching arguments/keywords
            arguments_part = BasicFunctions.close_brackets("".join(line.split(fun_name)[_indx+1:]))
            called_arguments = CallManager.find_call_arguments(arguments_part)
            if len(called_arguments) > len(derived_type.members):
                break
            # If keywords are used and their names do not match the member names, it wont be a construcor call
            member_names = [m.name for m in derived_type.members]
            keywords = [argument.split("=")[0].strip() for argument in called_arguments if NatureDeterminer.is_keyword_argument(argument)]
            if any(kw not in member_names for kw in keywords):
                break
            # Check we are not misreading a variable with the same name as the derived type
            if re.search(RegexPattern.array, f"{fun_name}{arguments_part}", re.I):
                block = module.get_block_by_line_index(line_index)
                try:
                    var = Getter.get_variable(fun_name, block, self.vault)
                    continue
                except Error.VariableNotFound:
                    return derived_type
            # If the argument types don't match, it cannot be a constructor either TODO

            # Else, return the derived type
            return derived_type
                
        return None
