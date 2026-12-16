from collections import defaultdict
from AutoRPE.UtilsRPE.logger import logger, clean_line
import AutoRPE.UtilsRPE.Classes.Procedure as Procedure
import AutoRPE.UtilsRPE.Classes.Subprogram as Subprogram
import AutoRPE.UtilsRPE.Classes.Module as Module
import AutoRPE.UtilsRPE.Classes.Interface as Interface
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.ObtainSourceFileInfo as ObtainSourceFileInfo
import AutoRPE.UtilsRPE.Getter as Getter
import AutoRPE.UtilsRPE.Inserter as Inserter
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.preprocess.Preprocessor as Preprocessor
import AutoRPE.UtilsRPE.TrackDependency as TrackDependency
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.Error as Error
from AutoRPE.UtilsRPE.Classes.CaseInsensitiveUtils import CaseInsensitiveDictionary, CaseInsensitiveList

def load_vault(path: str):
    """
    Load a serialized vault from disk.

    Parameters:
        path (str): Path to the serialized vault.

    Returns:
        Vault or None: Loaded vault, or None if an I/O error occurs.
    """
    import pickle
    try:
        return pickle.load(open(path, "rb"))
    except IOError:
        return None


def create_database(path_to_sources: str, extension: list[str], blacklist: list[str]):
    """
    Create a vault by loading, preprocessing and parsing Fortran source
    files and propagating variable dependencies.

    Parameters:
        path_to_sources (str): Path to the source code directory.
        extension (list[str]): Source file extensions to process.
        blacklist (list[str]): Files excluded from RPE transformations.

    Returns:
        Vault: Vault containing the parsed source code information.
    """
    # Initialize an empty database
    vault = Vault()
    vault.blacklist = blacklist
    # Load all the files in the provided path with extension
    file_list = BasicFunctions.load_sources(path_to_sources, extension)

    # Removes comment and join split lines
    Preprocessor.clean_sources(file_list)
    # Fill database with info from input files
    ObtainSourceFileInfo.parse_sources(file_list, vault, extension)
    # Fill "same_as" properties of variables, i.e. the list of variables that are not independent
    TrackDependency.propagate_dependencies(vault, "var_dependency")

    return vault


class Vault:
    """
    Central database containing information extracted from Fortran source
    code, including modules, variables, procedures, interfaces and dependencies.

    Provides methods for retrieving source code elements, resolving
    dependencies and managing variable precision information.

    Attributes:
        modules (dict): Modules indexed by name.
        variables (CaseInsensitiveList): Variables stored in the vault.
        variables_dictionary (CaseInsensitiveDictionary): Variables indexed by name.
        block_dictionary (dict): Blocks indexed by class and name.
        interfaces_dictionary (dict): Interfaces indexed by name.
        procedures_dictionary (dict): Procedure lookup dictionary.
        dictionary_of_calls (dict): Subprogram call information.
        derived_types (CaseInsensitiveList): Derived type definitions.
        variables_hash_table (dict): Variables indexed by hash identifier.
        indexed_variables (dict): Variables indexed by numerical identifier.
        precision_modules (dict): Modules containing precision specifiers.
        blacklist (list[str]): Files excluded from RPE transformations.
    """
    def __init__(self):
        """
        Initialize an empty vault and its associated data structures.
        """
        self.modules = {}
        self.variables = CaseInsensitiveList()
        self.variables_dictionary = CaseInsensitiveDictionary()
        self.block_dictionary = defaultdict(dict)
        self.interfaces_dictionary = {}
        self.procedures_dictionary = {}
        self.dictionary_of_calls = defaultdict(list)
        self.derived_types = CaseInsensitiveList()
        self.variables_hash_table = {}
        self.indexed_variables = {}
        self.precision_modules = {}
        self.blacklist = []

    def add_block(self, block: Procedure.Procedure | Interface.Interface, add_var: bool=True):
        """
        Register a block in the vault and optionally register its variables.

        Parameters:
            block (Procedure or Interface): Block to register.
            add_var (bool, optional): Whether to register the block's variables.
                Defaults to True.
        """
        block_name_type = type(block).__name__
        if block_name_type not in self.block_dictionary.keys():
            self.block_dictionary[block_name_type] = CaseInsensitiveDictionary()
        try:
            self.block_dictionary[type(block).__name__][block.name] += [block]
        except KeyError:
            self.block_dictionary[type(block).__name__][block.name] = [block]

        # Interface's  variables have already been added
        if add_var:
            for variable in block.variables:
                try:
                    self.variables_dictionary[variable.name] += [variable]
                except KeyError:
                    self.variables_dictionary[variable.name] = [variable]

    def get_block_list(self, only_class: list[str]=None, exclude_class: list[str]=[]):
        """
        Retrieve a flattened list of blocks filtered by class.

        Parameters:
            only_class (list[str], optional): Block classes to include.
            exclude_class (list[str], optional): Block classes to exclude
                when only_class is not specified.

        Returns:
            list: Blocks matching the specified criteria.
        """
        import functools
        import operator
        ret_val = []
        if only_class is None:
            only_class = [v for v in self.block_dictionary.keys() if v not in exclude_class]
        for block_type in self.block_dictionary.keys():
            if block_type in only_class:
                # Convert dict_values obj to list
                ret_val.extend(list(self.block_dictionary[block_type].values()))

        # Return a flattened list
        return functools.reduce(operator.iconcat, ret_val, [])

    def add_scope_info(self):
        """
        Identify enclosing scopes for internal subprograms and standalone
        subprograms declared through interfaces.
        """
        # Only functions and Subroutines have the scope for the moment
        only_class = ['Function', 'SubRoutine']
        block_list = self.get_block_list(only_class=only_class)
        # Cycle on the list and check which block declares subprograms
        for block in block_list:
            for declared_sbp in block.declares:
                # Retrieve the object
                declared_sbp = self.get_subprogram_by_name(declared_sbp, subprogram=block, block_type=only_class, module=block.module)
                # Add the info about mother block to the scope
                declared_sbp.scope = block
        for module in self.modules.values():
            if module.is_module or not module.subprogram:
                continue
            subprogram = [sbp for sbp in module.subprogram if sbp.name.lower() == module.name.lower()]
            if subprogram:
                subprogram = subprogram[0]
            else: continue
            try:
                interfaced_subprogram = [subr for subr in self.block_dictionary["SubRoutine"][subprogram.name] if subr.interface_block]
            except KeyError:
                interfaced_subprogram = [subr for subr in self.block_dictionary["Function"][subprogram.name] if subr.interface_block]
            #if len(interfaced_subprogram) > 1: print("!!!!!!!!!!!!!!! MORE THAN ONE")
            if interfaced_subprogram:
                subprogram.scope = interfaced_subprogram[0].module

    def index_variables(self):
        """
        Populate the dictionary of variables indexed by their assigned IDs.
        """
        for variable in self.variables:
            if variable.id is not None:
                self.indexed_variables[variable.id] = variable

    def fill_hash_table(self):
        """
        Populate the variable hash table using variable hash identifiers,
        if the table is empty.
        """
        if not self.variables_hash_table:
            for variable in self.variables:
                self.variables_hash_table[variable.hash_id] = variable

    def get_variable_from_namelist_by_name(self, var_name: str, namelist: str):
        """
        Retrieve a variable belonging to a specified namelist.

        Parameters:
            var_name (str): Variable name.
            namelist (str): Namelist name.

        Returns:
            Variable: Matching variable.

        Raises:
            VariableNotFound: If no matching variable is found.
        """
        var = [var for var in self.variables if
               var.name.lower() == var_name.lower() and var.appears_in_namelist and namelist in var.appears_in_namelist]
        if len(var) > 0:
            return var[0]
        else:
            raise Error.VariableNotFound

    def get_variable_by_name(self, var_name: str, procedure: Procedure.Procedure, check_associated_vars: bool=False):
        """
        Retrieve a variable by name, considering local scope, accessible
        variables, host association and variables stored in the vault.

        Parameters:
            var_name (str): Variable name.
            procedure (Procedure): Procedure from which the variable is accessed.
            check_associated_vars (bool, optional): Whether to prioritize
                associated variables. Defaults to False.

        Returns:
            Variable: Matching variable.

        Raises:
            VariableNotFound: If the variable cannot be resolved.
        """
        # If check_associated_vars is set to True, we should first check those, since otherwise it will be checked
        # as a last resource and by then a variable (that is not the one we are looking for) might be found.
        if check_associated_vars and procedure.associated_elements:
            if var_name in procedure.associated_elements:
                return Getter.get_variable(procedure.associated_elements[var_name], procedure, self)

        # If not, we start with the regular procedure:
        # 1. Search just among the accessible variables of the procedure
        try:
            private_variables = procedure.get_accessible_variable_by_name(var_name)

            if len(private_variables) == 1:
                return private_variables[0]
            # A variable has been declared both as global (procedure.name == main ) and as private procedure variable
            elif len(private_variables) > 1:
                # We check hierarchically
                try:
                    shadow_var = [v for v in private_variables if v in procedure.variables][0]
                except IndexError:
                    try:
                        shadow_var = [v for v in private_variables if v in procedure.module.variables][0]
                    except IndexError:
                        try:
                            shadow_var = [v for v in private_variables if v in procedure.module.accessible_var][0]
                        except IndexError:
                            raise Error.VariableNotFound

                clean_line()
                logger.warning("A global variable %s has been shadowed " % private_variables[0].name)
                return shadow_var
        except KeyError:
            private_variables = []
        
        # 2. It is possible that some variables are host-associated, and are declared in parent subroutines, or even imported
        # in those parent subroutines. We check if that is the case:
        # TODO: check if we should also check associated variables of the parent subprograms
        host_associated_variables = []
        parent_procedures = Getter.get_parent_procedure(procedure)
        for pp in parent_procedures:
            # First check for declared variables:
            host_associated_variables += [c for c in pp.variables if c.name.lower() == var_name.lower()]
            # Then check for imported ones
            host_associated_variables += [pp.accessible_var[c][0] for c in pp.accessible_var.keys() if c.lower() == var_name.lower()]
        if len(host_associated_variables):
            return host_associated_variables[0]
        
        # 3. In cases where a subprogram is interfaced in another module, but that module actually contains a subroutine
        # instead of a module, it could be that some variables are not stored in module.main, when they are actually declared
        # in main (the main procedure is actually a subroutine of the same name, not the module).
        # TODO: this could be merged with the 4. method, by adding it in the if condition along use_only and indirect accessible vars.
        if isinstance(procedure.scope, 'Module.Module') and not procedure.scope.is_module:
            main_procedure_subroutine = [proc for proc in procedure.scope.subprogram if proc.name.lower() == procedure.scope.name.lower()]
            # If said procedure is found, search there:
            if main_procedure_subroutine:
                try:
                    shadow_var = self.get_variable_by_name(var_name, main_procedure_subroutine[0])
                    return shadow_var
                except:
                    pass

        # 4. Finally we search among all variables stored in vault, including associated vars if specified so
        try:
            global_variables = self.variables_dictionary[var_name]
        except KeyError:
            raise Error.VariableNotFound

        # Just one var exists with this name
        if len(global_variables) == 1:
            return global_variables[0]
        elif len(global_variables) > 1:
            var = [c for c in global_variables if c in procedure.module.indirect_accessible_var
                                                     + procedure.module.use_only]  # TODO: make sure this part is correct
            if len(var) == 0:
                raise Error.VariableNotFound(f"Variable {var_name} couldn't be found in {procedure.name}.")
            return var[0]

    def get_variable_by_id(self, var_id: int):
        """
        Retrieve a variable by its assigned identifier.

        Parameters:
            var_id (int): Variable identifier.

        Returns:
            Variable: Matching variable.

        Raises:
            KeyError: If the identifier is not found.
        """
        # Purpose: Retrieve a variable by id
        return self.indexed_variables[var_id]

    def get_variable_by_info(self, var_name: str, var_procedure: str, var_module: str):
        """
        Retrieve a variable using its name, procedure and module.

        Parameters:
            var_name (str): Variable name.
            var_procedure (str): Procedure name.
            var_module (str): Module name.

        Returns:
            Variable: Matching variable.

        Raises:
            KeyError: If the generated hash identifier is not found.
        """
        var_hash = BasicFunctions.hash_from_list([var_name, var_procedure, var_module])
        return self.variables_hash_table[var_hash]

    def get_external_function_by_info(self, name: str, procedure_name: str, module_name: str):
        """
        Retrieve an external function declared within a specified procedure.

        Parameters:
            name (str): External function name.
            procedure_name (str): Name of the declaring procedure.
            module_name (str): Name of the containing module.

        Returns:
            Function: Matching external function.

        Raises:
            KeyError: If the module cannot be found.
            ProcedureNotFound: If the declaring procedure cannot be found.
            SubprogramNotFound: If the external function is not declared.
        """
        try:
            subprogram = [subprgrm for subprgrm in self.modules[module_name].subprogram if subprgrm.name == procedure_name][0]
        except IndexError:
            raise Error.ProcedureNotFound(f"Procedure {procedure_name} not found in module {module_name}.")
        try:
            return subprogram.declared_externals[name]
        except KeyError:
            raise Error.SubprogramNotFound(f"External function {name} not declared in {procedure_name}.")

    def get_variable_from_hash(self, var_hash: str):
        """
        Retrieve a variable using its hash identifier.

        Parameters:
            var_hash (str): Variable hash identifier.

        Returns:
            Variable: Matching variable.

        Raises:
            KeyError: If the hash identifier is not found.
        """
        return self.variables_hash_table[var_hash]

    def get_subprogram_by_name(self, subprogram_name: str,
                               subprogram: Subprogram,
                               block_type: list[str]=None,
                               module: 'Module'=None):
        """
        Retrieve a subprogram by name, considering imported procedures,
        module information and block types.

        Parameters:
            subprogram_name (str): Name of the subprogram to retrieve.
            subprogram (Procedure or Interface): Context of the lookup.
            block_type (list[str], optional): Block types to search.
            module (Module, optional): Module used to resolve ambiguous names.

        Returns:
            Subprogram: Matching subprogram.

        Raises:
            ProcedureNotFound: If the subprogram cannot be resolved.
        """
        if block_type is None:
            block_type = self.block_dictionary.keys()
        # Purpose: Retrieve a subprogram by name
        for bt in block_type:
            block_dictionary = self.block_dictionary[bt]
            try:
                block = block_dictionary[subprogram_name]
                # Check among directly imported subprograms (fastest way):
                if isinstance(subprogram, Subprogram.Subprogram):                       # We exclude interfaces/procedures because they dont have this attribute
                    subpr = [spr for spr in subprogram.use_only_subpr                   # Check among imported subprograms
                            if spr.name == subprogram_name                              # Check that they have the same name
                            and any(spr in lst for lst in block_dictionary.values())]   # Check that they have same block-type
                    if len(subpr) == 1 and subpr[0] in block:
                        return subpr[0]

                # Otherwise check in vault
                if module is not None and len(block) > 1:
                    try:
                        block = [module.get_subprogram(subprogram, subprogram_name)]
                    except Error.ProcedureNotFound:
                        # It might be that we have two subprograms with the same name, but one is the interfaced one
                        # If the interfaced one corresponds to the same file as the call, we take that
                        same_file_block = [bl for bl in block if bl.module == module]
                        if same_file_block:
                            return same_file_block[0]
                        block = sorted(block, key=lambda x: x.start_end[0])
                        # If the first one is a standalone subroutine and the second one is interfaced, we return the first:
                        if block[0].name.lower() in self.modules and block[1].interface_block:
                            return block[0]
                        else:
                            raise Error.ProcedureNotFound("Procedure %s not found in procedure dictionary" % subprogram_name)
                return block[0]
            except KeyError:
                continue
        # The procedure hasn't been found in the dictionary with specified types
        raise Error.ProcedureNotFound("Procedure %s not found in procedure dictionary" % subprogram_name)

    def get_derived_type_constructor(self, item: str):
        """
        Retrieve a derived type definition by name.

        Parameters:
            item (str): Derived type name.

        Returns:
            DerivedType or None: Matching derived type, or None if not found.
        """
        try:
            return [dt for dt in self.derived_types if dt.name.lower() == item.lower()][0]
        except (IndexError, KeyError) as e:
            return None

    def add_module_use(self, module: 'Module.Module', use: list['Module.Module'], indirect_accessible_mod: list['Module.Module']):
        """
        Recursively identify modules accessible through USE dependencies.

        Parameters:
            module (Module): Module whose dependencies are explored.
            use (list[Module]): Modules already accessible.
            indirect_accessible_mod (list[Module]): Accumulated indirect dependencies.

        Returns:
            list[Module]: Indirectly accessible modules.
        """
        # Check this module contains "use" statement
        for mu in module.accessible_mod:
            # Exclude already visited nodes
            if mu not in indirect_accessible_mod + use:
                # Append this module to the list so it will be not visited twice
                indirect_accessible_mod.append(mu)
                # Recursively compute the list of accessible modules
                self.add_module_use(mu, use, indirect_accessible_mod)
        # return list of visited modules
        return indirect_accessible_mod

    def fill_indirect_accessible_mod(self):
        """
        Populate the indirectly accessible modules of each module by
        recursively resolving USE dependencies.
        """
        # Loop through the modules and deep search all the used modules
        for module in self.modules.values():
            # Store the property in the indirect_accessible_mod
            for use in module.accessible_mod:
                indirect_accessible_mod = []
                module.indirect_accessible_mod.extend(self.add_module_use(use,
                                                                          module.accessible_mod+module.indirect_accessible_mod,
                                                                          indirect_accessible_mod))

    def fill_sbp_variables_dict(self):
        """
        Resolve subprogram imports and populate the dictionaries of
        local and accessible variables for functions and subroutines.
        """

        # Get list of subprograms
        subprograms = self.get_block_list(only_class=['Function', 'SubRoutine'])

        for sub in subprograms:
            list_of_accessible_variables = []
            list_of_accessible_subprograms = []
            if len(sub.use_only_variables):
                # Go through all the import statement
                for module in sub.use_only_variables:
                    # Add to the list just the imported variables
                    if module.count("only"):
                        used_var = module.split("only")[1].replace(":", "").strip()
                        used_module_name = module.split("only")[0].replace(",", "").strip()
                        for var in used_var.split(","):
                            try:
                                used_module = self.modules[used_module_name]
                            except KeyError:
                                continue  #externals #TODO: find a more robust way
                            variable = [v for v in used_module.variables if v.name.lower() == var.strip().lower()]
                            if variable:
                                list_of_accessible_variables.append(variable[0])
                            # Although we are looking for variables, some of the imported items can also be subprograms
                            subpr = [s for s in used_module.subprogram if s.name.lower() == var.strip().lower()]
                            if subpr:
                                list_of_accessible_subprograms.append(subpr[0])
                    else:
                        # Add all the variables, if the module is not external
                        try:
                            used_module = self.modules[module]
                            list_of_accessible_variables.extend(used_module.variables)
                        except KeyError:
                            continue
                # Add the variables imported from that module (some are duplicated)
                sub.use_only_variables = list(set(list_of_accessible_variables))
                sub.use_only_subpr = list(set(list_of_accessible_subprograms))

            # The info is complete, we can build the dictionary
            sub.fill_dictionary_of_variable()
            sub.fill_dictionary_of_accessible_var()

    def add_inheritance(self):
        """
        Resolve module dependencies and populate directly and indirectly
        accessible variables, including reverse module dependencies.
        """
        import functools
        import operator

        # Fill the list of accessible modules looking at use statements
        self.fill_indirect_accessible_mod()

        # Add objects accessible through a use statement
        for module in self.modules.values():
            # Add global variables of the used modules
            accessible_variables = [um.variables for um in module.accessible_mod]
            # Add variable imported with use only statement
            accessible_variables.append([uo for uo in module.use_only])
            # Generate a single list and initialize the corresponding module property
            module.accessible_var = functools.reduce(operator.iconcat, accessible_variables, [])
            # Add public var of used modules to indirectly accessible var
            for indirect_accessible_mod in module.indirect_accessible_mod:
                if indirect_accessible_mod not in module.accessible_mod:
                    module.indirect_accessible_var.extend(indirect_accessible_mod.variables)

        # Loop through the list to see which modules use mine
        for module in self.modules.values():
            for mu in module.accessible_mod+module.indirect_accessible_mod:
                if module not in mu.used_by:
                    mu.used_by.append(module)

    def expand_derived_types(self):
        """
        Resolve inheritance relationships between derived types and
        populate their dictionaries of accessible variables.
        """
        for derived_type in self.derived_types:
            if derived_type.extended_structure is not None:
                # Save mother structure in extension
                struct_to_extend = [s for s in self.derived_types if s.name.lower() == derived_type.extended_structure.lower()][0]
                struct_to_extend.extension = derived_type
                # Save extension the mother structure
                derived_type.extension = struct_to_extend
            # Now that everything is stored, we can fill the accessible variables
            derived_type.fill_dictionary_of_accessible_var()

    def store_external_data_structures(self):
        """
        Identify variable types that are neither recognized intrinsic types
        nor known derived types, and register them as external derived types.
        """
        # Derived data types to avoid
        avoid_types = (
            [dt.name.lower() for dt in self.derived_types] +
            ['char', 'character', 'integer', 'logical', 'complex', 'procedure'] +
            [*VariablePrecision.real_id] +
            ['rpe', "undefined"]
        )

        # Stores names of external data type used in declarations
        # Use set() to avoid duplicates
        external_types = set(v.type for v in self.variables if v.type is not None and v.type.lower() not in avoid_types)

        # Store the external derived type along with the others
        for external_t in external_types:
            self.derived_types.append(Procedure.DerivedType(external_t, None, is_external=True))

    def generate_namelist_precisions(self, filename: str="namelist_precisions"):
        """
        Generate a precision namelist for variables with assigned IDs,
        initializing their mantissa precision to 52 bits.

        Parameters:
            filename (str, optional): Output namelist filename.
                Defaults to 'namelist_precisions'.
        """
        from os.path import abspath

        # Get the list of rpe variables that had an id assigned
        assigned_rpe_vars = [var for var in self.variables if var.id is not None]
        # The id sorts them alphabetically
        assigned_rpe_vars.sort(key=lambda x: x.id)
        line_text = "emulator_variable_precisions(%d) = %d\t! Variable:%24s\tRoutine:%22s\tModule:%16s\n"
        # Create a namelist with all variables set to double precision
        with open(filename, "w") as namelist:
            namelist.write("! namelist variable precisions\n&precisions\n")
            for var in assigned_rpe_vars:
                namelist.write(
                    line_text % (var.id, 52, var.name, var.procedure.name, var.procedure.module.name))
            namelist.write("/\n")
        print("\nNamelist written to " + abspath(filename))

    def remove_banned_variables(self, filename: str):
        """
        Mark variables listed in a file and their associated variables
        as excluded from precision analysis.

        Parameters:
            filename (str): Path to the file containing banned variables.
        """
        banned_variables = SourceManager.load_variable_list(filename, vault=self)
        for var in banned_variables:
            var.is_banned = True
            for var_hash in var.same_as:
                v = self.get_variable_from_hash(var_hash)
                v.is_banned = True

    def set_cluster_id(self):
        """
        Identify clusters of dependent RPE variables and assign cluster
        identifiers to eligible variables used in the analysis.
        """
        # Variables have to enter the analysis and belonging to a cluster
        def condition(v):
            if v.type == 'rpe_var' and v.id is not None and v.is_used:
                if len([av for av in v.same_as if self.get_variable_from_hash(av).is_used]) > 1:
                    return True
            return False

        # Now divide variables by cluster
        cluster = []
        for var in self.variables:
            if condition(var):
                var.same_as.sort()
                if var.same_as not in cluster:
                    cluster.append(var.same_as)

        cluster.sort(key=lambda x: len(x))

        # Enumerate variables in clusters and assign a progressive id
        for cluster_id, uc in enumerate(cluster):
            cluster_variables = [self.get_variable_from_hash(h) for h in uc]
            for var in cluster_variables:
                if condition(var):
                    var.cluster_id = cluster_id

    def add_used_variables(self, filename: str):
        """
        Mark non-banned variables listed in a file as used and assign
        their cluster identifiers.

        Parameters:
            filename (str): Path to the file containing used variables.
        """
        used_variables = SourceManager.load_variable_list(filename, vault=self, is_used=True)[0]
        for var in used_variables:
            if not var.is_banned:
                var.is_used = True
        # Set cluster id using is_used property
        self.set_cluster_id()

    def save(self, path: str):
        """
        Serialize the vault and save it to disk.

        Parameters:
            path (str): Output path for the serialized vault.
        """
        import sys
        from os.path import abspath
        import pickle
        # This workaround is needed to allow pickle to write the file, don't know yet about its risks
        sys.setrecursionlimit(10000)
        print("\nVault successfully dumped to ", abspath(path))
        pickle.dump(self, open(path, "wb"))

    def get_precisions_module(self):
        """
        Looks for the file(s) or modules in which the working precision specifier is defined. Creates a list
        with all modules where kind specifiers are declared, as well as a separate list with precision specifier
        modules for the working precision ones.
        """
        self.precision_modules = {'all':[], 'wp':[]}
        # All modules
        for specifier in VariablePrecision.lookup_table.keys():  # Only interested in reals ofc
            self.precision_modules["all"] += [var.module for var in self.variables if var.name.lower() == specifier and var.is_kind_specifier]
        self.precision_modules["all"] = list(set(self.precision_modules["all"]))
        # Working precisions
        for specifier in VariablePrecision.working_precision_specifiers:
            if specifier not in self.variables_dictionary:
                continue

            if specifier not in self.precision_modules:
                self.precision_modules[specifier] = []
            # Look for variables with the name of the specifier
            found_variables = self.variables_dictionary[specifier]
            for var in found_variables:
                if var.module not in self.precision_modules[specifier]:
                    # TODO: Do we want the modules to be added in self.precision_modules[specifier]
                    # or in  self.precision_modules[VariablePrecision.lookup_table[specifier]]????
                    self.precision_modules[specifier].append(var.module)

    def check_precision_modules(self):
        """
        Makes sure that all kind specifiers used in the module are being imported. Sometimes it happens that originally only wp was being used,
        and so it was imported via "USE par_kind, only : wp"; but after adding casts and changing precisions, dp is also used, but not imported.
        """
        precision_modules = self.precision_modules["all"]
        for module in self.modules.values():
            var_list_to_check = module.variables + [var for subprogram in module.subprogram if not isinstance(subprogram, Interface.Interface) for var in subprogram.variables]
            # Only grab those vars whose type appears in the lookup table (reals, basically)
            var_list_to_check = [var for var in var_list_to_check if var.type and var.type in VariablePrecision.lookup_table]
            for variable in var_list_to_check:
                module.used_kind_specifiers.add(variable.type)
                    
            # Check if all used kind specifiers are imported (or the whole module is imported), or the specifiers already exist in module
            if module.is_precision_module:
                continue
            for kind_specifier in module.used_kind_specifiers:
                kind_specifier_var = [precision_mod.main.get_variable_by_name(kind_specifier) for precision_mod in precision_modules if precision_mod.main.get_variable_by_name(kind_specifier) is not None]
                if not kind_specifier_var:
                    print(f"Could not find module for kind specifier {kind_specifier}")
                    continue
                kind_specifier_var = kind_specifier_var[0]
                # We check if the variable is among the accessible variables of the module, or if the precision module where kind_specifier is defined
                # is among the accessible modules of our module
                if (kind_specifier_var not in module.variables + module.accessible_var + module.use_only and # TODO: should we take into account the indirect_accessible_vars????
                    kind_specifier_var.module not in module.accessible_mod +  module.indirect_accessible_mod):
                    # we need to import it!
                    Inserter.import_module(self, module, kind_specifier_var)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}()"


    def update_files_from_blacklist(self, check_vars: bool = False):
        """
        Mark modules not included in the blacklist for RPE transformations.

        Parameters:
            check_vars (bool, optional): Currently unused. Defaults to False.
        """
        lowercase_blacklist = [elem.lower() for elem in self.blacklist]

        for module in self.modules.values():
            if module.filename.lower() in lowercase_blacklist:
                continue
            else:
                module.rpe_file = True