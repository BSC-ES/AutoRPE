from AutoRPE.UtilsRPE.Classes.Procedure import Procedure
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import re


class Subprogram(Procedure):
    """
    Represent a Fortran subprogram and manage its arguments, variables,
    interfaces and internal subprograms.

    Attributes:
        dummy_arguments (list[Variable]): Dummy arguments of the subprogram.
        mandatory_da (list[Variable]): Mandatory dummy arguments.
        interface (Interface or list[Interface] or None): Associated interfaces.
        declares (list[str]): Names of declared internal subprograms.
        has_mixed_interface (bool): Whether the subprogram has a mixed-precision interface.
        is_external (bool): Whether the subprogram is external.
        use_only_variables (list[Variable]): Variables imported through USE ONLY statements.
        use_only_subpr (list): Subprograms imported through USE ONLY statements.
        level (int): Subprogram level.
        internal_call (list): Internal subprogram calls.
        declared_externals (dict): External functions declared within the subprogram.
    """
    def __init__(self, _name: str, module: 'Module', is_external=False):
        """
        Initialize a subprogram object.

        Parameters:
            _name (str): Subprogram name.
            module (Module): Module containing the subprogram.
            is_external (bool, optional): Whether the subprogram is external.
                Defaults to False.
        """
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

    def get_variable_by_position(self, position: int):
        """
        Retrieve a dummy argument by its position.

        Parameters:
            position (int): Position of the dummy argument.

        Returns:
            Variable: Matching dummy argument.

        Raises:
            VariableNotFound: If no argument exists at the specified position.
        """
        for variable in self.dummy_arguments:
            if variable.position == position:
                return variable
        raise Error.VariableNotFound(f"Variable in {self.name} not found in position {position}")

    def fill_dictionary_of_variable(self):
        """
        Populate the dictionary of local variables, indexed by name.
        """
        for var in self.variables:
            self.variables_dictionary[var.name] = var

    def fill_dictionary_of_accessible_var(self):
        """
        Populate the dictionary of accessible variables using variables
        from the subprogram, its module, its enclosing scope and
        USE ONLY imports.
        """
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
        Identify internal subprogram declarations and store their names
        in the declares attribute.

        Parameters:
            subprogram_lines (list[str]): Source code lines of the subprogram.
        """
        internal_subprograms = [re.search(RegexPattern.subprogram_declaration, l, re.I) for l in subprogram_lines
                                if re.search(RegexPattern.subprogram_declaration, l, re.I)]

        if internal_subprograms:
            subprogram_names = [i_s.group(2) for i_s in internal_subprograms]
            self.declares = subprogram_names

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name})"


class SubRoutine(Subprogram):
    """
    Represent a Fortran subroutine, extending the Subprogram class.
    """
    def __init__(self, _name: str, module: 'Module', is_external=False):
        """
        Initialize a subroutine object.

        Parameters:
            _name (str): Subroutine name.
            module (Module): Module containing the subroutine.
            is_external (bool, optional): Whether the subroutine is external.
                Defaults to False.
        """
        super(SubRoutine, self).__init__(_name, module, is_external)


class Function(Subprogram):
    """
    Represent a Fortran function, extending the Subprogram class.

    Attributes:
        return_value: Return value of the function.
        type (str or None): Return type or external function identifier.
        statement_function (bool): Whether the function is a statement function.
    """
    def __init__(self, _name: str, module: 'Module', is_external=False):
        """
        Initialize a function object.

        Parameters:
            _name (str): Function name.
            module (Module): Module containing the function.
            is_external (bool, optional): Whether the function is external.
                Defaults to False.
        """
        super(Function, self).__init__(_name, module, is_external)
        self.return_value = None
        self.type = "external" if self.is_external else None
        self.statement_function = False


class Argument:
    """
    Represent a subprogram argument and its associated information.

    Attributes:
        name (str): Argument name.
        keyword (bool): Whether the argument is passed by keyword.
        type (str or None): Argument type.
        variable (Variable or None): Associated variable.
    """
    def __init__(self, name: str, keyword=False, _type: str=None, var: 'Variable'=None):
        """
        Initialize an argument object.

        Parameters:
            name (str): Argument name.
            keyword (bool, optional): Whether the argument is passed by keyword.
                Defaults to False.
            _type (str, optional): Argument type.
            var (Variable, optional): Associated variable.
        """
        self.name = name
        self.keyword = keyword
        self.type = _type
        self.variable = var