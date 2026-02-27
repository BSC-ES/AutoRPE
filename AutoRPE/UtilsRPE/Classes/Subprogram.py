from AutoRPE.UtilsRPE.Classes.Procedure import Procedure
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import re


class Subprogram(Procedure):
    def __init__(self, _name, module, is_external=False):
        super(Subprogram, self).__init__(_name, module)
        self.dummy_arguments = []
        self.mandatory_da = []
        self.interface = None
        self.declares = []
        self.has_mixed_interface = False
        # External subroutine will just have this attribute to true
        self.is_external = is_external
        # Case in which a use statement is found inside a subroutine definition
        self.use_only_variables = []
        self.use_only_subpr = []
        self.level = -1
        self.internal_call = []
        # External functions that are declared within the subprogram
        self.declared_externals = {}

    def get_variable_by_position(self, position):
        for variable in self.dummy_arguments:
            if variable.position == position:
                return variable
        raise Error.VariableNotFound(f"Variable in {self.name} not found in position {position}")

    def fill_dictionary_of_variable(self):
        for var in self.variables:
            self.variables_dictionary[var.name] = var

    def fill_dictionary_of_accessible_var(self):

        for var in self.variables + self.module.variables + self.module.accessible_var:
            self.add_accessible_var(var)

        if self.scope is not None:
            for var in self.scope.variables:
                self.add_accessible_var(var)

        try:
            # Main, Interface and TYPE do not have this attribute
            for var in self.use_only_variables:
                self.add_accessible_var(var)
        except AttributeError:
            pass

    def get_internal_subprograms(self: 'Subprogram', subprogram_lines: list[str]) -> None:
        """
        Looks for internal subprograms declared within the subprogram we are analyzing, and updates
        the subprogram.declares field if any IS is found.
        """ 
        internal_subprograms = [re.search(RegexPattern.subprogram_declaration, l, re.I) for l in subprogram_lines
                                if re.search(RegexPattern.subprogram_declaration, l, re.I)]

        if internal_subprograms:
            subprogram_names = [i_s.group(2) for i_s in internal_subprograms]
            self.declares = subprogram_names

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name})"


class SubRoutine(Subprogram):
    def __init__(self, _name, module, is_external=False):
        super(SubRoutine, self).__init__(_name, module, is_external)


class Function(Subprogram):
    def __init__(self, _name, module, is_external=False):
        super(Function, self).__init__(_name, module, is_external)
        self.return_value = None
        self.type = "external" if self.is_external else None
        self.statement_function = False


class Argument:
    def __init__(self, name, keyword=False, _type=None, var=None):
        self.name = name
        self.keyword = keyword
        self.type = _type
        self.variable = var