from typing import List
import AutoRPE.UtilsRPE.Error as Error
import AutoRPE.UtilsRPE.Classes.Variable as Variable
from AutoRPE.UtilsRPE.Classes.CaseInsensitiveUtils import CaseInsensitiveDictionary


class Procedure:
    """
    Represent a Fortran procedure or scope and manage its variables,
    accessible variables and associated elements.

    Attributes:
        name (str): Procedure name.
        module (Module): Module containing the procedure.
        variables (list[Variable]): Variables declared within the procedure.
        accessible_var (CaseInsensitiveDictionary): Accessible variables indexed by name.
        variables_dictionary (CaseInsensitiveDictionary): Local variables indexed by name.
        associated_elements (list): Associated variable references.
        start_end (list[int] or None): Start and end line indices.
        interface_block (bool): Whether the procedure belongs to an interface block.
        scope (Procedure or None): Enclosing procedure, if any.
    """
    def __init__(self, _name: str, module: 'Module'):
        """
        Initialize a procedure object.

        Parameters:
            _name (str): Procedure name.
            module (Module): Module containing the procedure.
        """
        self.name = _name
        self.module = module
        self.variables = []
        self.accessible_var = CaseInsensitiveDictionary()
        self.variables_dictionary = CaseInsensitiveDictionary()
        self.associated_elements = []
        self.start_end = None
        self.interface_block = False
        self.scope = None

    def add_variable(self, _variable: Variable.Variable):
        """
        Register a variable and update its procedure reference.

        Parameters:
            _variable (Variable): Variable to register.
        """
        try:
            assert isinstance(_variable, Variable.Variable)
        except AssertionError:
            pass
        _variable.procedure = self
        self.variables.append(_variable)

    def get_variable_by_name(self, name: str):
        """
        Retrieve a local variable by name, considering associated elements.

        Parameters:
            name (str): Name of the variable to retrieve.

        Returns:
            Variable or None: Matching variable, or None if not found.
        """
        # In the pre-processing phase this dictionary is empty
        if self.variables_dictionary:
            try:
                return self.variables_dictionary[name]
            except KeyError:
                try:
                    # TODO: check if we shuold access original_var_name or self.associated_elements[name]
                    original_var_name = self.associated_elements[name].split("%")[0]
                    return self.get_variable_by_name(original_var_name)
                except KeyError:
                    return None
        else:
            for variable in self.variables:
                if variable.name.lower() == name.lower():
                    return variable

    def add_accessible_var(self, var: Variable.Variable):
        """
        Register a variable in the dictionary of accessible variables.

        Parameters:
            var (Variable): Accessible variable to register.
        """
        try:
            self.accessible_var[var.name] += [var]
        except KeyError:
            self.accessible_var[var.name] = [var]

    def get_accessible_variable_by_name(self, name: str):
        """
        Retrieve accessible variables matching a given name.

        Parameters:
            name (str): Variable name.

        Returns:
            list[Variable]: Matching accessible variables.

        Raises:
            KeyError: If no matching variable is found.
        """
        # In the pre-processing phase this dictionary is empty
        try:
            return self.accessible_var[name]
        except KeyError as err:
            for key, variable in self.accessible_var.items():
                if name.lower() == key.lower():
                    return variable
            raise err
            raise AssertionError(f"{name} in {self.name}")
            for variable in self.variables:
                if variable.name.lower() == name.lower():
                    return variable
    
    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name} parent={self.module})"
    
    def procedure_lines(self) -> List[str] :
        """
        Retrieve the line information objects belonging to the procedure.

        Returns:
            list[LineInfo]: Line information associated with the procedure.
        """
        return [l for i,l in enumerate(self.module.line_info) if l.block == self]

    def executable_part(self) -> int:
        """
        Identify the end of the specification part of the procedure.

        Returns:
            int: Index of the first recognized executable statement or
                CONTAINS statement within the procedure's lines, or -1
                if neither is found.
        """
        import re

        def find_specification_end(lines: list[str]):
            """
            Identify where the specification part ends in a Fortran module or program.
            
            Args:
                lines (list of str): List of lines from the Fortran source code.
            
            Returns:
                int: The index of the line where the specification part ends.
                    For modules, this is the line with `contains`.
                    For programs, this is the first executable statement.
            """
            # Define patterns for key transitions
            contains_pattern = re.compile(r"^\s*contains\s*$", re.IGNORECASE)  # `contains` keyword
            executable_pattern = re.compile(r"^\s*(call|do|if|write|read|open|close|stop|return|end\s+program)\b", re.IGNORECASE)
            
            for i, line in enumerate(lines):
                stripped_line = line.strip().lower()

                # Check for the `contains` keyword (module case)
                if contains_pattern.match(stripped_line):
                    return i

                # Check for an executable statement (program case)
                if executable_pattern.match(stripped_line):
                    return i

            # If no transition is found, return -1 (no execution part)
            return -1
        lines = [l.line for l in self.procedure_lines() if l.line_number < len(self.module.lines)]
        return find_specification_end(lines)

        


class DerivedType(Procedure):
    """
    Represent a Fortran derived type and manage its members and inheritance.

    Attributes:
        members (list[Variable]): Members of the derived type.
        is_external (bool): Whether the derived type is external.
        extended_structure: Parent derived type reference, if any.
        extension: Additional information about type inheritance.
    """
    def __init__(self, _name: str, module: 'Module', _extended_structure=None, is_external=False):
        """
        Initialize a derived type object.

        Parameters:
            _name (str): Name of the derived type.
            module (Module): Module containing the derived type.
            _extended_structure (optional): Parent derived type reference.
            is_external (bool, optional): Whether the type is external.
                Defaults to False.
        """
        super(DerivedType, self).__init__(_name, module)
        self.members = []
        self.is_external = is_external
        self.extended_structure = _extended_structure
        self.extension = None

    def add_member(self, _variable: Variable.Variable):
        """
        Register a member and update its procedure reference.

        Parameters:
            _variable (Variable): Member to register.
        """
        _variable.procedure = self
        self.members.append(_variable)

    def get_variable(self, item: str):
        """
        Retrieve a variable by name using a case-insensitive comparison.

        Parameters:
            item (str): Variable name.

        Returns:
            Variable or None: Matching variable, or None if not found.
        """
        for variable in self.variables:
            if variable.name.lower() == item.lower():
                return variable

    def get_member_by_position(self, position: int):
        """
        Retrieve a derived type member by its position.

        Parameters:
            position (int): Position of the member.

        Returns:
            Variable: Matching member.

        Raises:
            VariableNotFound: If no member exists at the specified position.
        """
        for member in self.members:
            if member.position == position:
                return member
        raise Error.VariableNotFound("Variable not found in position %d" % position)

    def fill_dictionary_of_accessible_var(self):
        """
        Populate the dictionary of accessible variables with the variables
        declared within the derived type.
        """
        for var in self.variables:
            self.accessible_var[var.name] = [var]

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name} parent={self.module})"