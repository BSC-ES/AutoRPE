class Current_block:
    def __init__(self, _Module_main=None):
        if _Module_main is None:
            self.routine = None
            self.module_name = ""
        else:
            self.routine = _Module_main
            self.module_name = _Module_main.module.name
        self.parent_block = None

