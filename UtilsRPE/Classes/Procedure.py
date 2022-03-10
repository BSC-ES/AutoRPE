import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.Classes.BasicStructures as BasicStructures


class Procedure:
    def __init__(self, _name, module):
        self.name = _name
        self.module = module
        self.variables = []
        self.interface = None
        self.scope = None
        self.declares = None
        self.dummy_arguments = []
        self.use = []
        self.accessible_var = {}
        self.variables_dictionary = {}

    def add_variable(self, _variable):
        try:
            assert isinstance(_variable, BasicStructures.Variable)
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

    def add_accessible_var(self, var):
        try:
            self.accessible_var[var.name] += [var]
        except KeyError:
            self.accessible_var[var.name] = [var]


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

    def fill_dictionary_of_accessible_var(self):
        for var in self.variables:
            self.accessible_var[var.name] = [var]

