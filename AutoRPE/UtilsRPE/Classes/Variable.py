import itertools


class Variable:
    """
    Represent a Fortran variable and manage its attributes, precision,
    allocation information and relationships with other variables.

    Attributes:
        id: Variable identifier.
        incremental_number (int): Sequential identifier assigned at creation.
        module (Module): Module containing the variable.
        procedure (Procedure): Procedure containing the variable.
        name (str): Variable name.
        type (str): Current variable type.
        original_type (str): Original variable type.
        dimension (int): Number of array dimensions.
        is_dummy_argument (bool): Whether the variable is a dummy argument.
        intent (str or None): Intent of the dummy argument.
        is_global (bool): Whether the variable belongs to the main scope.
        is_optional (bool or None): Whether the argument is optional.
        is_retval (bool): Whether the variable is a function return value.
        is_pointer (bool): Whether the variable is a pointer.
        is_kind_specifier (bool): Whether the variable defines a kind specifier.
        position (int or None): Position in the argument or member list.
        mandatory_position (int or None): Position among mandatory arguments.
        is_allocatable (bool): Whether the variable is allocatable.
        allocate_info (AllocateInfo): Allocation information.
        appears_in_namelist (bool): Whether the variable appears in a namelist.
        is_used_in_external (bool or None): Whether the variable is used in
            an external procedure.
        precision: Assigned numerical precision.
        is_parameter (bool or None): Whether the variable is a parameter.
        is_member_of: Derived type to which the variable belongs.
        same_as (list): Identifiers of equivalent or associated variables.
        hash_id (str): Hash identifier based on the variable name,
            procedure and module.
        is_used (bool): Whether the variable is used in the source code.
        cluster_id (int): Identifier of the associated variable cluster.
        is_banned (bool): Whether the variable is excluded from precision analysis.
        declaration (str or None): Original variable declaration.
    """
    # Increment the var number automatically every time a variable is created
    incremental_number = itertools.count().__next__

    def __init__(self, procedure: 'Procedure', _name: str, _type: str, _dimension: int, _module: 'Module', _declaration: str=None):
        """
        Initialize a variable object and its associated attributes.

        Parameters:
            procedure (Procedure): Procedure containing the variable.
            _name (str): Variable name.
            _type (str): Variable type.
            _dimension (int): Number of array dimensions.
            _module (Module): Module containing the variable.
            _declaration (str, optional): Original variable declaration.
        """
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
        self.id = None
        self.incremental_number = Variable.incremental_number()
        self.module = _module
        self.procedure = procedure
        self.name = _name
        self.type = _type
        self.original_type = _type
        self.dimension = _dimension
        self.is_dummy_argument = False
        self.intent = None
        self.is_global = True if self.procedure.name == 'main' else False
        self.is_optional = None
        self.is_retval = False
        self.is_pointer = False
        self.is_kind_specifier = False
        self.position = None
        self.mandatory_position = None
        self.is_allocatable = False
        self.allocate_info = AllocateInfo(None, False)
        self.appears_in_namelist = False
        self.is_used_in_external = None
        self.precision = None
        self.is_parameter = None
        self.is_member_of = None
        self.same_as = []
        self.hash_id = BasicFunctions.hash_from_list([self.name, self.procedure.name, self.module.name])
        # to be used in the analysis
        self.is_used = False
        self.cluster_id = -1
        self.is_banned = False
        self.declaration = _declaration

        self.check_type()

    def check_type(self):
        """
        Check the variable type and identify external or imported
        elements from their declarations when the type is undefined.

        Raises:
            AssertionError: If neither a type nor a declaration is available.
        """
        if self.type is None:
            if self.declaration:
                if self.declaration.lower().count("external"):
                    self.type = "external"
                elif self.declaration.lower().count("import"):
                    self.type = "import" # TODO: handle this at some point
            else:
                raise AssertionError(f"Type of {self} is None")


    def is_equal_to(self, other: 'Variable'):
        """
        Compare two variables based on their name, type, derived type
        membership, dimension and pointer attribute.

        Parameters:
            other (Variable): Variable to compare against.

        Returns:
            bool: True if the compared attributes match, False otherwise.
        """
        return self.name == other.name and \
               self.type == other.type and \
               self.is_member_of == other.is_member_of and \
               self.dimension == other.dimension and \
               self.is_pointer == other.is_pointer

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(name={self.name} parent={self.procedure})"
    
    def description(self):
        """
        Generate a detailed description of the variable and its attributes.

        Returns:
            str: Formatted description of the variable.
        """
        description_str = f"""
        Name: {self.name}
        Procedure: {self.procedure}
        Module: {self.module}
        Type: {self.type}
        ID: {self.id}
        Incremental Number: {self.incremental_number}
        Original Type: {self.original_type}
        Dimension: {self.dimension}
        Is Dummy Argument: {self.is_dummy_argument}
        Intent: {self.intent}
        Is Global: {self.is_global}
        Is Optional: {self.is_optional}
        Is Retval: {self.is_retval}
        Is Pointer: {self.is_pointer}
        Is Kind-specifier: {self.is_kind_specifier}
        Position: {self.position}
        Mandatory Position: {self.mandatory_position}
        Is Allocatable: {self.is_allocatable}
        Allocate Info: {self.allocate_info}
        Appears in Namelist: {self.appears_in_namelist}
        Is Used in External: {self.is_used_in_external}
        Precision: {self.precision}
        Is Parameter: {self.is_parameter}
        Is Member Of: {self.is_member_of}
        Same As: {self.same_as}
        Hash ID: {self.hash_id}
        Is Used: {self.is_used}
        Cluster ID: {self.cluster_id}
        Is Banned: {self.is_banned}
        """
        return description_str.strip()


class AllocateInfo:
    """
    Store information about the allocation status of a variable.

    Attributes:
        line_info (LineInfo or None): Information about the allocation statement.
        is_deallocated (bool): Whether the variable has been deallocated.
    """
    def __init__(self, _line_info: 'LineInfo', _is_deallocated):
        """
        Initialize the allocation information of a variable.

        Parameters:
            _line_info (LineInfo or None): Information about the allocation statement.
            _is_deallocated (bool): Whether the variable has been deallocated.
        """
        self.line_info = _line_info
        self.is_deallocated = _is_deallocated
    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(line_info={self.line_info} is_deallocated={self.is_deallocated})"

