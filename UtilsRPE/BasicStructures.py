import AutoRPE.UtilsRPE.Error as Error
import itertools


def generate_dict_key(el_types, el_dimensions, el_intent=None, uniform=None):
    import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
    import hashlib
    # Create a key agnostic on the real type
    el_types = el_types[:]
    if uniform == 'all':
        # Perform a copy not to modify the args in input
        for index, t in enumerate(el_types):
            if t in list(VariablePrecision.real_id) + ["rpe_var"]:
                el_types[index] = "uniform_real"
    elif uniform == 'in':
        # Perform a copy not to modify the args in input
        for index, i in enumerate(el_intent):
            if i == 'in' and el_types[index] in list(VariablePrecision.real_id) + ["rpe_var"]:
                el_types[index] = "uniform_real"
    else:
        el_types = el_types[:]
        for index, t in enumerate(el_types):
            if t == 'wp':
                el_types[index] = VariablePrecision.value_of_working_precision['wp']

    key = [len(el_types)] + el_types + el_dimensions

    string_to_hash = "".join([str(k) for k in key])
    hash_object = hashlib.md5(string_to_hash.encode())
    return hash_object.hexdigest()


class SourceFile:
    def __init__(self, _filename, extension, lines=[], text=""):
        self.path = _filename
        self.filename = self.path.split("/")[-1]
        self.module_name = self.filename.replace(extension, "")
        self.lines = lines
        self.text = text
        # h90 files included through #include clause
        self.header_files = []
        self.dictionary_of_definition = {}

    def read_file(self, _filename, no_strip):
        try:
            with open(_filename) as f:
                self.text = f.read()
                if not no_strip:
                    self.lines = [l.strip() for l in self.text.split("\n")]
                else:
                    self.lines = [l for l in self.text.split("\n")]
        except UnicodeDecodeError:
            raise Error.ExceptionNotManaged("The file %s contains non UTF-8 character.\n"
                                            " Please clean, and retry." % self.path)

    def rebuild_text(self, strip=False):
        # self.text = "".join([l + "\n" for l in self.lines[:] if l.strip()])
        old_lines = self.lines[:]
        self.lines = []
        for line in old_lines:
            if line.count("\n"):
                self.lines.extend(line.split("\n"))
            else:
                self.lines.append(line)
        if strip:
            self.text = "".join([l + "\n" for l in self.lines[:] if l.strip()])
        else:
            self.text = "".join([l + "\n" for l in self.lines[:]])
        # Remove las line that is an artificial empty line
        self.text = self.text[:-1]

    def save_file(self, file_path=None):
        if file_path:
            path = file_path + "/" + self.filename
        else:
            path = self.path
        # Update text so as to save to disk the most updated version
        self.rebuild_text()
        with open(path, "w") as output_file:
            output_file.write(self.text)

    def preprocess_header_file(self):
        import re
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions

        # Avoid including files more than once
        self.header_files = list(set(self.header_files))
        # Some header files include themselves, avoid infinite loop
        self.header_files = [f for f in self.header_files if f != self]

        for file in self.header_files:
            for line in file.lines:
                line = BasicFunctions.remove_comments(line)
                if re.search("#\s*define", line):
                    line = line.split("define")[1]
                    defined_function = re.search(r'\w+\(', line, re.I)
                    if defined_function:
                        # Store definition without indexing
                        defined_function = BasicFunctions.close_brackets(line)
                        function_definition = line.replace(defined_function, "")
                    else:
                        defined_function = re.search(r'\w+', line, re.I).group()
                        function_definition = line.replace(defined_function, "")
                    try:
                        self.dictionary_of_definition[defined_function.strip()] += [function_definition.strip()]
                    except KeyError:
                        self.dictionary_of_definition[defined_function.strip()] = [function_definition.strip()]


class Variable:
    # Increment the var number automatically every time a variable is created
    incremental_number = itertools.count().__next__

    def __init__(self, procedure, _name, _type, _dimension, _module=None):
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
        self.id = None
        self.incremental_number = Variable.incremental_number()
        self.module = _module
        self.procedure = procedure
        self.name = _name
        self.type = _type
        self.dimension = _dimension
        self.is_dummy_argument = False
        self.intent = None
        self.is_optional = None
        self.is_retval = False
        self.is_pointer = False
        self.position = None
        self.is_allocatable = False
        self.appears_in_namelist = False
        self.is_used_in_external = False
        self.precision = None
        self.is_parameter = None
        self.is_member_of = None
        self.mutable = None
        self.same_as = []
        self.hash_id = BasicFunctions.hash_from_list([self.name, self.procedure.name, self.module.name])

    def is_equal_to(self, other):
        return self.name == other.name and \
               self.type == other.type and \
               self.is_member_of == other.is_member_of and \
               self.dimension == other.dimension and \
               self.is_pointer == other.is_pointer


class LineInfo:
    def __init__(self, line, index, loop_index, block):
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
        self.line = line
        self.line_number = index
        self.if_condition, self.unconditional_line = BasicFunctions.remove_if_condition(self.line, True)
        self.loop_depth = loop_index
        self.block = block

class Procedure:
    def __init__(self, _name, module):
        self.name = _name
        self.module = module
        self.variables = []
        self.precision = None
        self.interface = None
        self.scope = None
        self.declares = None
        self.dummy_arguments = []
        self.uses = []
        self.accessible_var = {}
        self.variables_dictionary = {}

    def add_variable(self, _variable):
        try:
            assert isinstance(_variable, Variable)
        except AssertionError:
            pass
        _variable.procedure = self
        self.variables.append(_variable)

    def get_variable_by_position(self, position):
        for variable in self.dummy_arguments:
            if variable.position == position:
                return variable
        raise Error.VariableNotFound("Variable not found in position %d" % position)

    def get_variable_by_name(self, name):
        # In the pre-processing phase this dictionary is empty
        if self.variables_dictionary:
            try:
                return self.variables_dictionary[name]
            except KeyError:
                None
        else:
            for variable in self.variables:
                if variable.name.lower() == name.lower():
                    return variable

    def fill_dictionary_of_variable(self):
        for var in self.variables:
            self.variables_dictionary[var.name] = var

    def add_accessible_var(self, var):
        try:
            self.accessible_var[var.name] += [var]
        except KeyError:
            self.accessible_var[var.name] = [var]

    def fill_dictionary_of_accessible_var(self):

        if isinstance(self, DerivedType):
            # TODO probably for extended structures I have to add the extension variables
            for var in self.variables:
                self.accessible_var[var.name] = [var]
            return

        for var in self.variables + self.module.variables + self.module.accessible_var:
            self.add_accessible_var(var)

        if self.scope:
            for var in self.scope.variables:
                self.add_accessible_var(var)

        try:
            # Main, Interface and TYPE do not have this attribute
            for var in self.use_only_variables:
                self.add_accessible_var(var)
        except AttributeError:
            pass


class DerivedType(Procedure):
    def __init__(self, _name, module, _extended_structure=None, is_external=False):
        super(DerivedType, self).__init__(_name, module)
        self.is_external = is_external
        self.extended_structure = _extended_structure
        self.extension = None

    def get_variable(self, item):
        for variable in self.variables:
            if variable.name.lower() == item.lower():
                return variable


class Module(SourceFile):
    def __init__(self, source_file, extension):
        super(Module, self).__init__(source_file.path, extension, source_file.lines, source_file.text)
        self.name = self.module_name
        self.main = Procedure("main", self)
        self.line_info = []
        self.variables = []
        self.precision = None
        self.uses = []
        self.used_by = []
        self.accessible_var = []
        self.indirect_accessible_var = []

    def add_variable(self, _variable):
        assert isinstance(_variable, Variable)
        _variable.procedure = self
        self.variables.append(_variable)

    def update_lineinfo(self):
        """Add lines that have been inserted for truncation, update line index accordingly"""
        self.lines = [l for l in self.lines if l.strip()]
        new_index = 0
        new_line_info = []
        for original_index, _line in enumerate(self.lines):
            split_count = _line.count("\n")
            if split_count:
                # All line's part belong to same block and have same loop depth, just a different line number
                for _i_line in _line.split("\n"):
                    new_line_info.append(LineInfo(_i_line, new_index,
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

        # Rebuild the text
        text = "".join([l + "\n" for l in self.lines[:]]).strip()
        # Now split the lines by marker
        self.lines = text.split("\n")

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
            self.line_info.append(LineInfo(_line, _index, loop_depth, block_stack[-1]))

    def update_block_stack(self, block_stack, _line, vault):
        """block_stack contains the block we are in wrt main: main, inside a function, inside a nested function, etc"""
        import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
        from AutoRPE.UtilsRPE.BasicFunctions import contain_literals
        import re

        _pattern = None
        # Declaration lines, do not contain literals (this way avoid masking literals)
        if not contain_literals(_line):
            if _line.lower().count("subroutine"):
                _pattern = RegexPattern.subroutine_declaration
                _group_idx = 1
            elif _line.lower().count("function"):
                _pattern = RegexPattern.function_declaration
                _group_idx = 1
            # Regex is needed here to avoid match like "END MODULE obs_types", and pop on an empty stack
            elif re.search(RegexPattern.name_occurrence % "type", _line, re.I):
                _pattern = RegexPattern.type_declaration
                _group_idx = 2
        # We are changing block
        if _pattern is not None:
            # We are exiting a block, get up one level in stack
            if _line.lower().find("end") == 0:
                block_stack.pop()
            # Entering a new block
            else:
                match = re.search(_pattern, _line, re.I)
                # Cases like variables names that contains "function" in it will not match
                if match:
                    block_name = match.group(_group_idx).strip()
                    current_block = vault.get_procedure_by_name(block_name, self.module_name)
                    if current_block is None:
                        raise Error.ProcedureNotFound
                    block_stack.append(current_block)


class Interface:
    def __init__(self, _name, module, is_abstract=False):
        self.name = _name
        self.module = module
        self.subprogram = []
        self.key = {}
        self.agnostic_key = {}
        self.is_abstract = is_abstract

    #
    def __getitem__(self, item):
        for subprogram in self.subprogram:
            if subprogram.name == item:
                return subprogram

    def generate_key(self):
        # Just in case that we have to regenerate the key, empty the dict
        self.key = {}
        self.agnostic_key['all'] = {}
        self.agnostic_key['in'] = {}
        for module_procedure in self.subprogram:
            mandatory_da = [dummy for dummy in module_procedure.dummy_arguments if not dummy.is_optional]
            mandatory_da_type = [da.type for da in mandatory_da]
            mandatory_da_dim = [da.dimension for da in mandatory_da]
            mandatory_da_intent = [da.intent for da in mandatory_da]
            key = generate_dict_key(mandatory_da_type, mandatory_da_dim)
            agnostic_key_all = generate_dict_key(mandatory_da_type, mandatory_da_dim,
                                                 el_intent=mandatory_da_intent, uniform='all')
            # This is needed in post processing phase, when just intent out/inout intent have to be coherent
            agnostic_key_in = generate_dict_key(mandatory_da_type, mandatory_da_dim,
                                                el_intent=mandatory_da_intent, uniform='in')
            # Create a unique key from interface argument starting from attribute
            self.key[key] = module_procedure.name
            try:
                # This key will store sp/dp version of interface
                self.agnostic_key['all'][agnostic_key_all] += [module_procedure.name]
            except KeyError:
                self.agnostic_key['all'][agnostic_key_all] = [module_procedure.name]
            try:
                # This key will match when cast on output args are needed
                self.agnostic_key['in'][agnostic_key_in] += [module_procedure.name]
            except KeyError:
                self.agnostic_key['in'][agnostic_key_in] = [module_procedure.name]

    def add_procedure(self, subprogram):
        assert isinstance(subprogram, SubRoutine) or isinstance(subprogram, Function)

        self.subprogram.append(subprogram)
        # Don't know it will be useful yet
        if not subprogram.interface:
            subprogram.interface = self
        elif isinstance(subprogram.interface, list):
            subprogram.interface.append(self)
        else:
            subprogram.interface = [subprogram.interface, self]


class SubRoutine(Procedure):
    def __init__(self, _name, module, is_external=False):
        super(SubRoutine, self).__init__(_name, module)
        # External subroutine will just have this attribute to true
        self.is_external = is_external
        # Case in which a use statement is found inside a subroutine definition
        self.use_only_variables = []


class Function(Procedure):
    def __init__(self, _name, module, is_external=False):
        super(Function, self).__init__(_name, module)
        self.is_external = is_external
        self.type = "external" if is_external else None
        self.use_only_variables = []


class Argument:
    def __init__(self, name, keyword=False, type=None, var=None):
        self.name = name
        self.keyword = keyword
        self.type = type
        self.variable = var


class SubprogramCall:
    def __init__(self, name, subprogram, block):
        self.name = name
        self.subprogram = subprogram
        self.block = block
        self.arguments = []
        self.dummy_arguments = []
        self.cast = None
        self.line_info = None

    @property
    def call(self):
        """Search for subprogram self.name on given line number, and return the call"""
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
        import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
        import re
        module = self.block.module
        if self.line_info is None:
            raise Error.ExceptionNotManaged("Line info has not been filled yet")
        line_number = self.line_info.line_number
        call = module.lines[line_number]
        match = re.search(RegexPattern.name_occurrence % self.name, call, re.I)
        return BasicFunctions.close_brackets(call[match.start():])
