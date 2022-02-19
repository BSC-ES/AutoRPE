
def split_vars_by_allocatable(variables):
    allocatables = [var for var in variables if (var.is_allocatable or var.is_pointer)]
    return allocatables, list(set(variables)-set(allocatables))


def split_by_appearance_in_namelist(variables):
    in_namelist = [var for var in variables if var.appears_in_namelist]
    not_in_namelist = [var for var in variables if not var.appears_in_namelist]
    return in_namelist, not_in_namelist


def split_vars_by_main(variables, vault):
    import AutoRPE.UtilsRPE.BasicStructures as BasicStructures
    # Get all variables not declared global
    not_in_main = [var for var in variables if var.procedure.name != "main"]
    # At this point all variables in main with allocatable or namelist have been excluded
    in_main = [var for var in variables if var.procedure.name == "main"]
    # Get all the structures not declared in main, that has a rpe member
    type_with_rpe_member = list(set([a.is_member_of.lower() for a in not_in_main if a.is_member_of]))
    # Get all the variables, non global, that has such a type
    not_in_main_rpe_member = [var for var in vault.variables if var.type.lower() in type_with_rpe_member
                              and not var.procedure.name == 'main']
    # Remove members from non global variables
    not_in_main = [v for v in not_in_main if not v.is_member_of and
                   v.intent != "in" and
                   not isinstance(v.procedure,  BasicStructures.DerivedType)]

    return not_in_main_rpe_member, not_in_main, in_main
