from AutoRPE.UtilsRPE.Classes.Procedure import Procedure
import AutoRPE.UtilsRPE.Classes.Variable as Variable
import AutoRPE.UtilsRPE.Classes.SourceFile as SourceFile
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.Getter as Getter
from AutoRPE.UtilsRPE.Classes.CaseInsensitiveUtils import CaseInsensitiveList, CaseInsensitiveSet
import re


class Module(SourceFile.SourceFile):
    def __init__(self, source_file, extension):
        super(Module, self).__init__(source_file.path, extension, source_file.lines,
                                     source_file.dictionary_of_masked_string)
        self.name = self.module_name.lower()
        self.is_module = self.determine_is_module()
        self.main = Procedure("main", self)
        self.line_info = []
        self.variables = []
        self.subprogram = []
        self.accessible_mod = []
        self.indirect_accessible_mod = []
        self.use_only = []
        self.used_by = []
        self.accessible_var = []
        self.accessible_sbp = []
        self.indirect_accessible_var = CaseInsensitiveList()
        self.indirect_accessible_sbp = []
        self.is_precision_module = False
        self.used_kind_specifiers = CaseInsensitiveSet()
        self.additional_precision_module = None   # Some modules do not use the module in which precision specifiers
                                                  # are defined because initially they are not needed. However, during
                                                  # fix_sources, some specifiers are introduced, which are unknown to
                                                  # the module. We make this var not None in those cases.

    def determine_is_module(self):
        if not self.lines: return True

        for line in self.lines:
            line = line.strip()
            if not line or line.startswith("!") or line.startswith("#"):
                continue
            break
        if not re.search(r"\s*(module|program)\b", line, re.I):
            return False
        else:
            return True

    def add_variable(self, _variable):
        assert isinstance(_variable, Variable.Variable)
        _variable.procedure = self
        self.variables.append(_variable)

    def update_lineinfo(self):
        """Add lines that have been inserted for truncation, update line index accordingly"""
        # Use old lines to update lineinfo
        old_lines = self.lines[:]
        new_index = 0
        new_line_info = []
        # Rebuild the text
        text = "".join([l + "\n" for l in self.lines[:]]).strip()
        # Update module lines so that line_info constructor can access the correct line
        self.lines = text.split("\n")
        # Update line info array: create new entry for all the lines that have been added
        for original_index, _line in enumerate(old_lines):
            split_count = _line.count("\n")
            if split_count:
                # All line's part belong to same block and have same loop depth, just a different line number
                for _i_line in _line.split("\n"):
                    new_line_info.append(LineInfo(new_index,
                                                  self.line_info[original_index].loop_depth,
                                                  self.line_info[original_index].block))
                    new_index += 1
            else:
                # Update line index in old obj
                self.line_info[original_index].line_number = new_index
                new_line_info.append(self.line_info[original_index])
                new_index += 1
        # Overwrite with new line info array
        self.line_info = new_line_info

    def create_block(self, vault):
        """For each line of the module store the "block", i.e. the object the procedure the line belongs to.
        A block can be: a subprogram definition or a data type declaration"""
        import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
        import re
        block_stack = [self.main]
        # Rebuild the text
        text = "".join([l.strip() + "\n" for l in self.lines[:] if l.strip()])
        # Now split the lines by marker
        self.lines = text.split("\n")
        loop_depth = 0
        for _index, _line in enumerate(self.lines):

            # Update the level stack in the array block_stack
            self.update_block_stack(block_stack, _line, vault)

            # Increment nesting index
            if re.search(RegexPattern.do_loop, _line, re.I):
                loop_depth += 1
            # Whenever a 'do loop' ends decrement nesting index
            # This way match bot the expression 'end do' and 'enddo' but excludes matches like 'enddo loop_name'
            elif re.search(RegexPattern.end_do_loop, _line, re.I):
                loop_depth -= 1

            # Store the line, line_index, loop_depth and block stack into an obj     
            self.line_info.append(LineInfo(_index, loop_depth, block_stack[-1]))

    def update_block_stack(self, block_stack, _line, vault):
        """block_stack contains the block we are in wrt main: main, inside a function, inside a nested function, etc"""
        import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
        import re

        _pattern = None
        # Declaration lines
        # Match standalone 'subroutine' or 'function'
        if re.search(r'\bsubroutine\b', _line, re.IGNORECASE):
            _block_type = "SubRoutine"
            _pattern = RegexPattern.subroutine_declaration
            _group_idx = 1
        elif re.search(r'\bfunction\b', _line, re.IGNORECASE):
            _pattern = RegexPattern.function_declaration
            _group_idx = 1
            _block_type = "Function"
        # Regex is needed here to avoid match like "END MODULE obs_types", and pop on an empty stack
        elif re.search(RegexPattern.name_occurrence % "type", _line, re.I):
            _pattern = RegexPattern.type_declaration
            _group_idx = 3
            _block_type = "DerivedType"
        # We are changing block (scoping units can also end with a single "end" statement, so in
        # this case _pattern will be None):
        if _pattern is not None or re.search(r"^s*end\s*$", _line, re.I):
            # We are exiting a block, get up one level in stack
            if _line.lower().find("end") == 0:
                block_stack.pop()
            # Entering a new block
            else:
                match = re.search(_pattern, _line, re.I)
                # Cases like variables names that contains "function" in it will not match
                if match:
                    block_name = match.group(_group_idx).strip()
                    current_block = self.get_block_by_name(block_name, vault, _block_type)
                    if current_block is None:
                        raise Error.ProcedureNotFound
                    block_stack.append(current_block)

    def get_block_by_name(self, block_name, vault, block_type: str=None):
        # Purpose: Retrieve a block by name. If block_type is specified,
        # it will only search among blocks of that type.

        for bt in vault.block_dictionary.keys():
            if bt not in [None, block_type]:
                continue
            block_dictionary = vault.block_dictionary[bt]
            try:
                block = block_dictionary[block_name]
                if len(block) > 1:
                    # this is safe until they start to define functions inside functions
                    block_for_module = [b for b in block if b.module.name == self.name]
                    if len(block_for_module) == 0:
                        continue
                    return block_for_module[0]

                return block_dictionary[block_name][0]
            except KeyError:
                continue

        return None

    def get_block_by_line_index(self, line_index: int):
        """
        Given the line index within a module, it returns the block (Subprogram) the line belongs to.
        """
        for subprogram in self.subprogram:
            start_line, end_line = subprogram.start_end
            if start_line <= line_index and end_line >= line_index:
                return subprogram

    def get_variable(self, var_name, procedure_name):
        try:
            var = [var for var in self.variables if var_name.lower() == var.name.lower() and procedure_name.lower() == var.procedure.name.lower()][0]
        except IndexError:
            raise Error.VariableNotFound("Variable %s from procedure %s in module %s not found" %
                                         (var_name, procedure_name, self.name))
        return var

    def matches_lines(self: 'Module', subprogram: 'Subprogram', internal_subprogram: 'Subprogram'):
        # Check if internal_subprogram is an internal-subprogram of subprogram (by checking line indexes)
        if subprogram.start_end[0] < internal_subprogram.start_end[0] and subprogram.start_end[1] > internal_subprogram.start_end[1]:
            return True
        return False

    def get_subprogram(self: 'Module', block: 'Subprogram', subprogram_name: str):
        ret_val = [s for s in self.subprogram if s.name == subprogram_name]
        if ret_val:
            if len(ret_val) > 1:
                # There are at least two subprograms with the same name (probably internal programs of different subprograms).
                # We select the one we need by checking the line indexes match the block we are looking for.
                ret_val = [s for s in ret_val if self.matches_lines(block, s)]
                # If we still cannot identify it, we raise an error:
                if len(ret_val) > 1:
                    raise Error.ExceptionNotManaged('Subprogram %s was declared several times, cannot identify the correct one.' % subprogram_name)
                # TODO: this could be handled in a different order?
                if not ret_val:
                    ret_val = [s for s in self.subprogram if s.name == subprogram_name and not s.scope]

            return ret_val[0]
        else:
            for m in self.accessible_mod+self.indirect_accessible_mod:
                try:
                    ret_val = m.get_subprogram(block, subprogram_name)
                except Error.ProcedureNotFound:
                    continue
                if ret_val:
                    return ret_val

        raise Error.ProcedureNotFound

    def add_use_only_variables(self, vault):
        # Module might already be fixed
        if not self.use_only or isinstance(self.use_only[0], Variable.Variable):
            return
        # Otherwise, proceed to fix variables
        use_only = self.use_only.copy()
        self.use_only = []
        # Go through all use-only variables
        for var_name, module_name in use_only:
            # Recursively fix modules
            _used_module = vault.modules[module_name]
            _used_module.add_use_only_variables(vault)
            # When done, continue with current module
            try:
                # Check if there are renamed associations
                new_var_name, var_name = var_name.split("=>")[0].strip(), var_name.split("=>")[-1].strip()
                var = Getter.get_variable(var_name, vault.modules[module_name].main, vault)
            except Error.VariableNotFound:
                # It means a subprogram has been imported
                continue
            if new_var_name.lower() != var_name.lower() or var_name.lower() != var.name.lower():
                if var_name.lower() != var.name.lower():
                    var_name = var.name
                # TODO: which name should we use for the use_only vars? the original or the associate
                new_var = Variable.Variable(procedure=self.main, _name=new_var_name, _type=var.type,
                                            _module=self, _dimension=var.dimension)
                
                new_var.same_as.append(var.hash_id)
                new_var.is_parameter = var.is_parameter
                new_var.is_kind_specifier = var.is_kind_specifier
                self.main.associated_elements[new_var_name] = var_name
                self.variables.append(new_var)
                self.use_only.append(new_var)
                vault.variables.append(new_var)
                if new_var_name in vault.variables_dictionary:
                    vault.variables_dictionary[new_var_name].append(new_var)
                else:
                    vault.variables_dictionary[new_var_name] = [new_var]
            else:
                self.use_only.append(var)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name})"


class LineInfo:
    def __init__(self, index, loop_index, block):
        self.line_number = index
        self.block = block
        self.block_type = type(block).__name__
        self.loop_depth = loop_index

    @property
    def line(self):
        return self.block.module.lines[self.line_number]

    @property
    def if_condition(self):
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
        if_condition, _ = BasicFunctions.remove_if_condition(self.line, True)
        return if_condition
        
    @property
    def unconditional_line(self):
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
        return BasicFunctions.remove_if_condition(self.line)
