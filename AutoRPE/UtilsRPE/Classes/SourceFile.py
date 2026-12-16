import AutoRPE.UtilsRPE.Error as Error


class SourceFile:
    """
    Represent a Fortran source file and manage its contents,
    preprocessor definitions and masked strings.

    Attributes:
        path (str): Path to the source file.
        module_name (str): Module name inferred from the filename.
        filename (str): Name of the source file.
        lines (list[str]): Source code lines.
        header_files (list[SourceFile]): Included header files.
        dictionary_of_definition (dict): Preprocessor macro definitions.
        dictionary_of_masked_string (dict): Mapping of masked strings
            to their original contents.
        rpe_file (bool): Whether the file should be modified for RPE.
    """
    def __init__(self, _filename: str, extension: list[str], lines: list[str]=[], dictionary_of_masked_string: dict=None):
        """
        Initialize a source file object.

        Parameters:
            _filename (str): Path to the source file.
            extension (list[str]): Source file extensions.
            lines (list[str], optional): Initial source code lines.
            dictionary_of_masked_string (dict, optional): Mapping of
                masked strings to their original contents.
        """
        self.path = _filename
        self.module_name = self.path.split("/")[-1].split(".",1)[0]
        self.filename = self.path.split("/")[-1]
        for ext in extension:
            self.module_name = self.filename.split(".")[0]
        self.lines = lines
        # h90 files included through #include clause
        self.header_files = []
        self.dictionary_of_definition = {}
        self.dictionary_of_masked_string = {} if dictionary_of_masked_string is None else dictionary_of_masked_string
        self.rpe_file = False   # We add in this attribute whether the file is an rpe-file and should be edited (True)

    def read_file(self, _filename: str, no_strip: bool):
        """
        Read the source file and store its contents as a list of lines.

        Parameters:
            _filename (str): Path to the file to read.
            no_strip (bool): Whether to preserve leading and trailing whitespace.

        Raises:
            ExceptionNotManaged: If the file contains undecodable characters.
        """
        try:
            with open(_filename) as f:
                text = f.read()
                if not no_strip:
                    self.lines = [l.strip() for l in text.split("\n")]
                else:
                    self.lines = [l for l in text.split("\n")]
        except UnicodeDecodeError:
            raise Error.ExceptionNotManaged("The file %s contains non UTF-8 character.\n"
                                            " Please clean, and retry." % self.path)

    def update_module_lines(self):
        """
        Update the source code lines by splitting entries containing
        newline characters into individual lines.
        """
        old_lines = self.lines[:]
        self.lines = []
        for line in old_lines:
            if line.count("\n"):
                self.lines.extend(line.split("\n"))
            else:
                self.lines.append(line)

    def get_text(self):
        """
        Combine the source code lines into a single string.

        Returns:
            str: Source code with leading and trailing whitespace removed.
        """
        return "\n".join(l for l in self.lines).strip()

    def unmaks_string(self):
        """
        Restore masked strings in the source code using the dictionary
        of masked strings.
        """
        import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
        import re
        # Start from first key stored (From python3.6 dictionaries are ordered items)
        for _index, _line in enumerate(self.lines):
            # Once a key is hit substitutes it
            if _line.count("@"):
                self.lines[_index] = MaskCreator.unmask_from_dict(self.lines[_index], self.dictionary_of_masked_string)

    def save_file(self, file_path: str=None):
        """
        Update the source code lines, restore masked strings and save
        the resulting contents to disk.

        Parameters:
            file_path (str, optional): Output directory. If None, the
                original source file is overwritten.
        """
        if file_path:
            path = file_path + "/" + self.filename
        else:
            path = self.path
        # Update text so as to save to disk the most updated version
        self.update_module_lines()
        self.unmaks_string()
        with open(path, "w") as output_file:
            output_file.write(self.get_text())

    def preprocess_header_file(self):
        """
        Extract preprocessor macro definitions from included header files
        and store them in the dictionary of definitions.

        Duplicate header files and self-inclusions are excluded.
        """
        import re
        import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions

        # Avoid including files more than once
        self.header_files = list(set(self.header_files))
        # Some header files include themselves, avoid infinite loop
        self.header_files = [f for f in self.header_files if f != self]

        for file in self.header_files:
            for line in file.lines:
                line = BasicFunctions.remove_comments(line)
                if re.search(r"#\s*define", line):
                    line = line.split("define")[1]
                    defined_function = re.search(r'\w+\(', line, re.I)
                    if defined_function:
                        # Store definition without indexing
                        defined_function = BasicFunctions.close_brackets(line)
                        function_definition = line.replace(defined_function, "")
                    else:
                        defined_function = re.search(r'\w+', line, re.I).group()
                        function_definition = line.replace(defined_function, "")
                    try:
                        self.dictionary_of_definition[defined_function.strip()] += [function_definition.strip()]
                    except KeyError:
                        self.dictionary_of_definition[defined_function.strip()] = [function_definition.strip()]
