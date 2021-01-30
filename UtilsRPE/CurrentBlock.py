from AutoRPE.UtilsRPE.BasicFunctions import remove_literals
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.Error as Error
import re


class CurrentBlock:
    def __init__(self, main=None):
        if main is None:
            self.procedure = None
            self.module_name = ""
        else:
            self.procedure = main
            self.module_name = main.module.name
        self.parent_block = None

    # Routine to know if we are entering or exiting a procedure
    # If the line corresponds to the start of a procedure, returns the name of this procedure
    # If the line corresponds to the end of a procedure, returns None
    # If is neither one of these cases, returns the same procedure

    def in_which_block(self, _line, vault=None):
        _line = _line.strip()
        _line = remove_literals(_line)
        _pattern_sub = r"subroutine *(\w*) *\(*"
        _pattern_func = r"^[^:]*function\b *(\w+) *\(*"
        _pattern = None
        if _line.lower().count("subroutine"):
            _pattern = _pattern_sub
        elif _line.lower().count("function"):
            _pattern = _pattern_func
        elif _line.lower().find("type") == 0:
            _pattern = RegexPattern.simple_type_declaration
        # We are changing block
        if _pattern is not None:
            # We are exiting a block
            if _line.lower().find("end") == 0:
                # Check we are not exiting a nested function
                if self.parent_block is not None:
                    if self.parent_block == self.procedure:
                        self.parent_block = None
                        self.procedure = None
                    else:
                        self.procedure = self.parent_block
                else:
                    self.procedure = None

            # We are entering a new block
            else:
                match = re.search(_pattern, _line, flags=re.IGNORECASE)
                # cases like variables names that contains "function" in it will not match
                if match is not None:
                    block_name = match.groups(0)[0].strip()
                    if vault:
                        try:
                            # procedure = vault.get_procedure_by_name(block_name, module_name=self.module_name)
                            procedure = vault.procedures_dictionary[block_name]
                            if len(procedure)>1:
                                procedure = [p for p in procedure if p.module.name == self.module_name]
                                if len(procedure) > 1:
                                    raise Error.ExceptionNotManaged
                            procedure = procedure[0]
                            self.procedure = procedure
                            if self.parent_block is None:
                                self.parent_block = procedure
                        except Error.ProcedureNotFound:
                            self.procedure = None
                    else:
                        self.procedure = block_name
        return self
