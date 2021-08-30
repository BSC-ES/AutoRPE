import AutoRPE.UtilsRPE.Error as Error
import itertools


def generate_dict_key(el_types, el_dimensions, uniform=False):
    import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
    # Create a key agnostic on the real type
    if uniform:
        # Perform a copy not to modify the args in input
        el_types = el_types[:]
        for index, t in enumerate(el_types):
            if t in list(VariablePrecision.real_id) + ["rpe_var"]:
                el_types[index] = "uniform_real"

    key = [len(el_types)] + \
          el_types + \
          el_dimensions
    return hash(str(key))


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
        import AutoRPE.UtilsRPE.NatureDeterminer as NatureDeterminer
        import AutoRPE.UtilsRPE.Splitter as Splitter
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

    def is_equal_to(self, other):
        return self.name == other.name and \
               self.type == other.type and \
               self.is_member_of == other.is_member_of and \
               self.dimension == other.dimension and \
               self.is_pointer == other.is_pointer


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
        self.blocks = []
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

    def update_blocks(self, vault, remove_comments=False):
        """For each line of the module store the the "block",
        i.e. the object corresponding to the procedure the line belongs to.
        If the line corresponds to the start of a block, returns the name of this procedure
        If the line corresponds to the end of a block, returns main/father structure
        If is neither of these cases, returns the same block.
        A block can be: a subprogram or a data type"""
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
        import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
        import re
        block = self.main
        parent_block = block
        # Rebuild the text
        if not remove_comments:
            text = "".join([l + "\n" for l in self.lines[:] if l.strip()])
        else:
            text = ""
            for line in self.lines:
                # Remove comments, but not remove the line: we need line numbers to stay the same sa in the original
                line = BasicFunctions.remove_comments(line)
                # Remove preprocessor directives, not sure this is needed
                if line.count("#"):
                    line = ""
                text += line + "\n"

        self.lines = text.split("\n")
        # Reset the list
        self.blocks = []
        for _index, _line in enumerate(self.lines):
            _line = _line.strip()
            _line = BasicFunctions.remove_literals(_line)
            _pattern = None
            if _line.lower().count("subroutine"):
                _pattern = RegexPattern.subroutine_declaration
                _group_idx = 0
            elif _line.lower().count("function"):
                _pattern = RegexPattern.function_declaration
                _group_idx = 0
            elif _line.lower().count("type"):
                _group_idx = -1
                _pattern = RegexPattern.general_type_declaration
            # We are changing block
            if _pattern is not None:
                # We are exiting a block
                if _line.lower().find("end") == 0:
                    # Check we are not exiting a nested function
                    if parent_block is not None:
                        if parent_block == block:
                            parent_block = None
                            block = None
                        else:
                            block = parent_block
                    else:
                        block = None

                # We are entering a new block
                else:
                    match = re.search(_pattern, _line, flags=re.IGNORECASE)
                    # cases like variables names that contains "function" in it will not match
                    if match is not None:
                        block_name = match.groups()[_group_idx].strip()

                        try:
                            block = vault.get_procedure_by_name(block_name, self.module_name)
                        except Error.ProcedureNotFound:
                            block = None

                        if parent_block is None:
                            parent_block = block
            # For every line, stores the block which the line belongs to
            self.blocks.append(block)


class Interface:
    def __init__(self, _name, module, is_abstract=False):
        self.name = _name
        self.module = module
        self.subprogram = []
        self.key = {}
        self.agnostic_key = {}
        self.is_abstract = is_abstract

    def add_key(self, module_procedure):
        mandatory_da = [dummy for dummy in module_procedure.dummy_arguments if not dummy.is_optional]
        mandatory_da_type = [da.type for da in mandatory_da]
        mandatory_da_dim = [da.dimension for da in mandatory_da]
        key = generate_dict_key(mandatory_da_type, mandatory_da_dim)
        agnostic_key = generate_dict_key(mandatory_da_type, mandatory_da_dim, uniform=True)
        # Create a unique key from interface argument starting from attribute
        try:
            self.key[key] += [module_procedure.name]
        except KeyError:
            self.key[key] = [module_procedure.name]
        try:
            self.agnostic_key[agnostic_key] = [module_procedure.name]
        except KeyError:
            self.agnostic_key[agnostic_key] += [module_procedure.name]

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
    def __init__(self, name, type=None, var=None):
        self.name = name
        self.type = type
        self.variable = var


class SubprogramCall:
    def __init__(self, call, subprogram, block):
        self.call = call
        self.subprogram = subprogram
        self.block = block
        self.arguments = []
        self.dummy_arguments = []
