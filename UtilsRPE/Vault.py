import AutoRPE.UtilsRPE.SourceManager as SourceManager
import AutoRPE.UtilsRPE.BasicStructures as BasicStrucutures
import AutoRPE.UtilsRPE.Error as Error
import warnings


class Vault:
    def __init__(self):
        self.modules = []
        self.variables = []
        self.dictionary_of_variables = {}
        self.procedures = []
        self.procedures_dictionary = None
        self.subroutines = []
        self.functions = []
        self.interfaces = []
        self.derived_types = []
        self.external_type = []
        self.intrinsics = SourceManager.load_intrinsics() + ["rpe"]
        self.indexed_variables = None

    def add_module(self, module):
        self.modules.append(module)

    def __getitem__(self, item):
        for module in self.modules:
            if module.name == item:
                return module

    def process_procedures(self):
        # Purpose: Add the procedures defined in the modules to the list of procedures and classify by type.
        for module in self.modules:
            for procedure in module.procedures:
                if procedure not in self.procedures:
                    self.procedures.append(procedure)
        for procedure in self.procedures:
            if isinstance(procedure, BasicStrucutures.SubRoutine):
                if procedure not in self.subroutines:
                    self.subroutines.append(procedure)
            elif isinstance(procedure, BasicStrucutures.Function):
                if procedure not in self.functions:
                    self.functions.append(procedure)
            elif isinstance(procedure, BasicStrucutures.Interface):
                if procedure not in self.interfaces:
                    self.interfaces.append(procedure)
            elif isinstance(procedure, BasicStrucutures.DerivedType):
                if procedure not in self.derived_types:
                    self.derived_types.append(procedure)

        self.procedures_dictionary = {"all": {}, "functions": {}, "subroutines": {}, "interfaces": {}, "types": {}}
        for procedure in self.procedures:
            if not isinstance(procedure, BasicStrucutures.ModuleMain):
                # Determine which kind of procedure are we dealing with
                if isinstance(procedure, BasicStrucutures.Function):
                    procedure_group = "functions"
                elif isinstance(procedure, BasicStrucutures.SubRoutine):
                    procedure_group = "subroutines"
                elif isinstance(procedure, BasicStrucutures.Interface):
                    procedure_group = "interfaces"
                elif isinstance(procedure, BasicStrucutures.DerivedType):
                    procedure_group = "types"
                else:
                    raise AssertionError("Procedure type not found")

                # Add procedure to dictionary, in its own section and in the dictionary with all elements
                try:
                    self.procedures_dictionary[procedure_group][procedure.name.lower()]
                    self.procedures_dictionary["all"][procedure.name.lower()]
                    procedure_arr = self.procedures_dictionary[procedure_group][procedure.name.lower()]
                    if procedure not in procedure_arr:
                        procedure_arr.append(procedure)
                        self.procedures_dictionary[procedure_group][procedure.name.lower()] = procedure_arr
                        self.procedures_dictionary["all"][procedure.name.lower()] = procedure_arr
                    else:
                        print("Procedure %s defined more than once" % procedure.name)

                except KeyError:
                    self.procedures_dictionary[procedure_group][procedure.name.lower()] = [procedure]
                    self.procedures_dictionary["all"][procedure.name.lower()] = [procedure]

    def fill_dictionary_of_variables(self):
        # Creates a dictionary of variables.
        if not self.procedures:
            self.process_procedures()
        for procedure in self.procedures:
            if not isinstance(procedure, BasicStrucutures.Interface):
                for variable in procedure.variables:
                    try:
                        self.dictionary_of_variables[variable.name.lower()] += [variable]
                    except KeyError:
                        self.dictionary_of_variables[variable.name.lower()] = [variable]

    def index_variables(self):
        self.indexed_variables = {}
        for variable in self.variables:
            self.indexed_variables[variable.id] = variable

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
                    shadow_var = [v for v in private_variables if v in procedure.variables]
                    warnings.warn("A global variable %s has been shadowed " % private_variables[0].name)
                    return shadow_var[0]
                except IndexError:
                    try:
                        shadow_var = [v for v in private_variables if v in procedure.module.variables]
                        warnings.warn("A global variable %s has been shadowed " % private_variables[0].name)
                        return shadow_var[0]
                    except IndexError:
                        try:
                            shadow_var = [v for v in private_variables if v in procedure.module.accessible_var]
                            warnings.warn("A global variable %s has been shadowed " % private_variables[0].name)
                            return shadow_var[0]
                        except IndexError:
                            raise Error.VariableNotFound
        except KeyError:
            # Purpose: Retrieve a variable by name
            if not self.dictionary_of_variables:
                self.fill_dictionary_of_variables()
            try:
                # Search among all the variables stored in vault
                global_variables = self.dictionary_of_variables[var_name.lower()]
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

        # Few workarounds in case the vault does not have the indexed_variables
        try:
            self.indexed_variables
        except AttributeError:
            self.indexed_variables = None
        if not self.indexed_variables:
            self.index_variables()

        return self.indexed_variables[var_id]

    def get_function(self, item):
        # Purpose: Retrieve a function by name
        return self.get_procedure_by_name(item, procedure_type=BasicStrucutures.Function)

    def get_procedure_by_name(self, item, procedure_type=None, module_name=None):
        # Purpose: Retrieve a procedure by name
        item = item.lower()
        # TODO: This routine is quite expensive (16%), could be boosted using dictionaries.
        if not self.procedures or not self.procedures_dictionary:
            self.process_procedures()

        new_approach = True

        if new_approach:
            if procedure_type is None:
                procedure_group = "all"
            elif procedure_type == BasicStrucutures.Function:
                procedure_group = "functions"
            elif procedure_type == BasicStrucutures.SubRoutine:
                procedure_group = "subroutines"
            elif procedure_type == BasicStrucutures.Interface:
                procedure_group = "interfaces"
            elif procedure_type == BasicStrucutures.DerivedType:
                procedure_group = "types"
            else:
                raise AssertionError("Procedure type not found")

            try:
                procedure = self.procedures_dictionary[procedure_group][item]
                if len(procedure) > 1 and module_name is not None:
                    # this is safe until they start to define functions inside functions
                    return [proc for proc in procedure if proc.module.name == module_name][0]

                return self.procedures_dictionary[procedure_group][item][0]
            except KeyError:
                raise Error.ProcedureNotFound("Procedure with name %s not found" % item)

        else:
            for procedure in self.procedures:
                if procedure_type:
                    if procedure.name == item:
                        if isinstance(procedure, procedure_type):
                            return procedure
                elif procedure.name == item:
                    return procedure
            raise Error.ProcedureNotFound("Procedure with name %s not found" % item)

    def get_derived_type(self, item):
        # Purpose: Retrieve a derived type by name
        for dt in self.derived_types:
            if dt.name.lower() == item.lower():
                return dt

    def expand_use_statement(self):
        for module in self.modules:
            # Store use statement of my used modules
            additional_used_modules = []
            for um in module.uses:
                for var in um.variables:
                    module.accessible_var.append(var)
                if um.uses:
                    # Add module used by my use statement
                    for umu in um.uses:
                        # Exclude modules already present
                        if umu not in [additional_used_modules + module.uses]:
                            additional_used_modules.append(umu)

            # # Remove duplicates
            # additional_used_modules = set(additional_used_modules)
            #
            # # Remove input already in used statement
            # additional_used_modules = [aum for aum in additional_used_modules if aum not in module.uses]

            # On the first loop, used_modules will be: the use statement made by my used modules
            # On the second loop used_modules will be: the use statement made their used modules
            # Until I recursively visit all the used modules
            while not set(additional_used_modules) == set(module.uses):
                used_modules = []
                for aum in additional_used_modules:
                    module.uses.append(aum)
                    if aum.uses:
                        used_modules.extend(um.uses)
                additional_used_modules = set(used_modules + module.uses)

        # Add public var of used modules to available var
        for module in self.modules:
            for used_module in module.uses:
                if len(used_module.variables):
                    for var in used_module.variables:
                        # Store just the variables that are not from direct used modules
                        if var not in module.accessible_var:
                            module.indirect_accessible_var.append(var)

        # Loop through the list to see which modules use mine
        for module in self.modules:
            for mu in module.uses:
                if module not in mu.used_by:
                    mu.used_by.append(module)

        # Add info when a Func or a Sbr is using a use statement:
        for subprogram in self.functions + self.subroutines:
            list_of_accessible_variables = []
            if len(subprogram.use_only_variables):
                for index, module in enumerate(subprogram.use_only_variables):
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
                    subprogram.use_only_variables = list_of_accessible_variables
                else:
                    subprogram.use_only_variables = []
            subprogram.fill_dictionary_of_variable()
            subprogram.fill_dictionary_of_accessible_var()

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

    # Stores names of external data type used in declarations
    def store_external_datastructures(self):
        self.external_type = [v.type for v in self.variables if v.type not in
                              [dt.name.lower() for dt in self.derived_types] +
                              ['rpe_var', 'char', 'character', 'integer', 'logical', 'complex']]

    def generate_namelist_precisions(self, filename="namelist_precisions", exclude_double_precision=True):
        rpe_vars = [var for var in self.variables if var.type == "rpe_var"]
        assigned_rpe_vars = [var for var in rpe_vars if var.mutable]
        assigned_rpe_vars = sorted(assigned_rpe_vars, key=lambda x: x.id)
        line_text = "emulator_variable_precisions(%d) = %d\t! Variable:%24s\tRoutine:%22s\tModule:%16s\n"
        with open(filename, "w") as namelist:
            namelist.write("! namelist variable precisions\n&precisions\n")
            for var in assigned_rpe_vars:
                if var.precision == 52 and exclude_double_precision:
                    continue
                if var.precision is None:
                    continue
                try:
                    if var.untouchable:
                        continue
                except AttributeError:
                    pass
                namelist.write(
                    line_text % (var.id, var.precision, var.name, var.procedure.name, var.procedure.module.name))
            namelist.write("/\n")

    def assign_ids_to_immutable_variables(self):
        # Loop over rpe-variables and assign an id to those that don't have any, setting them to mutable=False
        last_id = max([v.id for v in self.variables if v.mutable is True])

        counter = last_id + 1
        for variable in self.variables:
            if variable.type == "rpe_var":
                if variable.id is None:
                    variable.id = counter
                    variable.mutable = False
                    counter += 1
