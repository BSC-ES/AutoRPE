import AutoRPE.UtilsRPE.Classes.Procedure as Procedure
import AutoRPE.UtilsRPE.Classes.Subprogram as Subprogram
import AutoRPE.UtilsRPE.Classes.Interface as Interface
import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.ObtainSourceFileInfo as ObtainSourceFileInfo
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.preprocess.Preprocessor as Preprocessor
import AutoRPE.UtilsRPE.TrackDependency as TrackDependency
import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.Error as Error
import warnings


def load_vault(path):
    import pickle
    try:
        return pickle.load(open(path, "rb"))
    except IOError:
        return None


def create_database(path_to_sources, extension=".f90"):
    # Initialize an empty database
    vault = Vault()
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
    def __init__(self):
        self.modules = []
        self.variables = []
        self.variables_dictionary = {}
        self.procedures_dictionary = {}
        self.interfaces_dictionary = {}
        self.dictionary_of_calls = {}
        self.derived_types = []
        self.variables_hash_table = {}
        self.indexed_variables = {}

    def __getitem__(self, item):
        for module in self.modules:
            if module.name == item:
                return module

    def add_procedure(self, procedure):
        try:
            self.procedures_dictionary[procedure.name] += [procedure]
        except KeyError:
            self.procedures_dictionary[procedure.name] = [procedure]

        if not isinstance(procedure, Interface.Interface):
            for variable in procedure.variables:
                try:
                    self.variables_dictionary[variable.name] += [variable]
                except KeyError:
                    self.variables_dictionary[variable.name] = [variable]

    def index_variables(self):
        for variable in self.variables:
            if variable.id is not None:
                self.indexed_variables[variable.id] = variable

    def fill_hash_table(self):
        if not self.variables_hash_table:
            for variable in self.variables:
                self.variables_hash_table[variable.hash_id] = variable

    def get_variable_from_namelist_by_name(self, var_name, namelist):
        var = [var for var in self.variables if
               var.name == var_name and var.appears_in_namelist and namelist in var.appears_in_namelist]
        if len(var) > 0:
            return var[0]
        else:
            raise Error.VariableNotFound

    def get_variable_by_name(self, var_name, procedure):
        # Search just among the accessible variables
        try:
            private_variables = procedure.accessible_var[var_name]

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
                warnings.warn("A global variable %s has been shadowed " % private_variables[0].name)
                return shadow_var
        except KeyError:
            try:
                # Search among all the variables stored in vault
                global_variables = self.variables_dictionary[var_name]
            except KeyError:
                raise Error.VariableNotFound
            # Just one var exists with this name
            if len(global_variables) == 1:
                return global_variables[0]
            elif len(global_variables) > 1:
                # A variable is used from a module indirectly imported

                var = [c for c in global_variables if c in procedure.module.indirect_accessible_var]
                return var[0]

    def get_variable_by_id(self, var_id):
        # Purpose: Retrieve a variable by id
        return self.indexed_variables[var_id]

    def get_variable_by_info(self, var_name, var_procedure, var_module):
        var_hash = BasicFunctions.hash_from_list([var_name, var_procedure, var_module])
        return self.variables_hash_table[var_hash]

    def get_variable_from_hash(self, var_hash):
        return self.variables_hash_table[var_hash]

    def get_procedure_by_name(self, item, module_name=None):
        # Purpose: Retrieve a procedure by name
        # item = item.lower()
        try:
            procedure = self.procedures_dictionary[item]
            if len(procedure) > 1 and module_name is not None:
                # this is safe until they start to define functions inside functions
                return [proc for proc in procedure if proc.module.name == module_name][0]

            return self.procedures_dictionary[item][0]
        except KeyError:
            return None

    def get_derived_type_constructor(self, item):
        try:
            return [dt for dt in self.derived_types if dt.name.lower() == item.lower()][0]
        except (IndexError, KeyError) as e:
            return None

    def expand_use_statement(self):
        for module in self.modules:
            # Store use statement of my used modules
            additional_used_modules = []
            for um in module.use:
                for var in um.variables:
                    module.accessible_var.append(var)
                if um.use:
                    # Add module used by my use statement
                    for umu in um.use:
                        # Exclude modules already present
                        if umu not in additional_used_modules + module.use:
                            additional_used_modules.append(umu)
            # Add variable imported with use only statement
            for uo in module.use_only:
                module.accessible_var.append(uo)
            # On the first loop, used_modules will be: the use statement made by my used modules
            # On the second loop used_modules will be: the use statement made by their used modules
            # Until I recursively visit all the used modules
            while not set(additional_used_modules) == set(module.use):
                used_modules = []
                for aum in additional_used_modules:
                    module.use.append(aum)
                    if aum.use:
                        used_modules.extend(um.use)
                additional_used_modules = set(used_modules + module.use)

        # Add public var of used modules to available var
        for module in self.modules:
            for used_module in module.use:
                module.indirect_accessible_var.extend(list(set(used_module.variables) - set(module.accessible_var)))

        # Loop through the list to see which modules use mine
        for module in self.modules:
            for mu in module.use:
                if module not in mu.used_by:
                    mu.used_by.append(module)

        # Add info when a Func or a Sbr is using a use statement:
        subprograms = [p for p in self.procedures_dictionary.values() if
                       isinstance(p[0], Subprogram.SubRoutine) or
                       isinstance(p[0], Subprogram.Function)]

        for subprogram in subprograms:
            # Subprograms with the same name are stored in a list associated with the same key
            for sub in subprogram:
                list_of_accessible_variables = []
                if len(sub.use_only_variables):
                    for index, module in enumerate(sub.use_only_variables):
                        if module.count("only"):
                            used_var = module.split("only")[1].replace(":", "").strip()
                            module = module.split("only")[0].replace(",", "").strip()
                            for var in used_var.split(","):
                                used_module = [m for m in self.modules if m.name == module][0]
                                variable = [v for v in used_module.variables if v.name == var.strip()]
                                if variable:
                                    list_of_accessible_variables.append(variable[0])
                        else:
                            used_module = [m for m in self.modules if m.name == module]
                            if used_module:
                                list_of_accessible_variables.extend(used_module[0].variables)
                    if list_of_accessible_variables:
                        sub.use_only_variables = list_of_accessible_variables
                    else:
                        sub.use_only_variables = []
                sub.fill_dictionary_of_variable()
                sub.fill_dictionary_of_accessible_var()

    def expand_derived_types(self):
        for derived_type in self.derived_types:
            if derived_type.extended_structure is not None:
                # Save mother structure in extension
                struct_to_extend = [s for s in self.derived_types if s.name == derived_type.extended_structure][0]
                struct_to_extend.extension = derived_type
                # Save extension the mother structure
                derived_type.extension = struct_to_extend
            # Now that everything is stored, we can fill the accessible variables
            derived_type.fill_dictionary_of_accessible_var()

    def store_external_data_structures(self):
        # Derived data types to avoid
        avoid_types = [dt.name.lower() for dt in self.derived_types] + ['char', 'character', 'integer', 'logical',
                                                                        'complex'] + [*VariablePrecision.real_id] + [
                          'rpe']

        # Stores names of external data type used in declarations
        # Use set() to avoid duplicates
        external_types = set(v.type for v in self.variables if v.type.lower() not in avoid_types)

        # Store the external derived type along with the others
        for external_t in external_types:
            self.derived_types.append(Procedure.DerivedType(external_t, None, is_external=True))

    def generate_namelist_precisions(self, filename="namelist_precisions"):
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

    def remove_banned_variables(self, filename):
        banned_variables = SourceManager.load_variable_list(filename, vault=self)
        for var in banned_variables:
            var.is_used = False
            for var_hash in var.same_as:
                v = self.get_variable_from_hash(var_hash)
                v.is_used = False

    def set_cluster_id(self):
        # Variables have to enter the analysis and belonging to a cluster
        def condition(v):
            if v.type == 'rpe_var' and v.id is not None and len(v.same_as) > 1:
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

        # Enumerate variables in clusters
        for cluster_id, uc in enumerate(cluster):
            cluster_variables = [self.get_variable_from_hash(h) for h in uc]
            for var in cluster_variables:
                if condition(var):
                    var.cluster_id = cluster_id

    def add_used_variables(self, filename):
        def condition(v):
            if v.id is not None and v.is_used:
                return True
            return False
        unused_variables = SourceManager.load_variable_list(filename, vault=self, is_used=True)[1]
        for var in unused_variables:
            var.is_used = False
        # Now divide variables by cluster
        matrix_cluster = [v.same_as for v in self.variables if condition(v) and len(v.same_as) > 1]
        unique_cluster = []
        for cluster in matrix_cluster:
            cluster.sort()
            if cluster not in unique_cluster:
                unique_cluster.append(cluster)

        unique_cluster.sort(key=lambda x: len(x))

        n_cluster = 0
        # Enumerate variables that does not belong to a cluster
        for v in self.variables:
            if condition(v) and not v.same_as:
                v.cluster_id = n_cluster
                n_cluster += 1

        # Enumerate all variables that belong to a cluster, but are alone entering the analysis
        for cluster_id, uc in enumerate(unique_cluster):
            cluster_variables = [self.get_variable_from_hash(h) for h in uc if condition(self.get_variable_from_hash(h))
                                 and self.get_variable_from_hash(h).is_used]
            if len(cluster_variables) < 2:
                unique_cluster.remove(uc)
                # It can be that  the cluster is empty, if is not, set the cluster id property
                if len(cluster_variables):
                    cluster_variables[0].cluster_id = n_cluster
                    n_cluster += 1
        # Enumerate variables in clusters
        for cluster_id, uc in enumerate(unique_cluster):
            cluster_variables = [self.get_variable_from_hash(h) for h in uc]
            for var in cluster_variables:
                if var.id is not None and v.is_used:
                    var.cluster_id = cluster_id + n_cluster

    def save(self, path):
        import sys
        from os.path import abspath
        import pickle
        # This workaround is needed to allow pickle to write the file, don't know yet about its risks
        sys.setrecursionlimit(10000)
        print("\nVault successfully dumped to ", abspath(path))
        pickle.dump(self, open(path, "wb"))
