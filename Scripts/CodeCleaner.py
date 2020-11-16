from AutoRPE.UtilsRPE.CodeTools import expand_sources
from AutoRPE.UtilsRPE.Functions import remove_comments
from AutoRPE.UtilsRPE.Cleaner import remove_empty_lines
from AutoRPE.UtilsRPE.SourceManager import store_lines_into_file, load_file



if __name__ == "__main__":
    from optparse import OptionParser
    parser = OptionParser()

    parser.add_option("-s", "--input-source", dest="input_source",
                      default=None, metavar="FILE")

    (options, args) = parser.parse_args()

    path = options.input_source

    if path is None:
        parser.print_help()
        exit(0)

    files = expand_sources(path)

    for index, fn in enumerate(files):
        # Read file
        lines = load_file(fn)
        # Remove comments ignoring preprocessor statements
        for line_index, line in enumerate(lines):
            if line[0] == "#":
                continue
            lines[line_index] = remove_comments(line)
        # Remove empty lines
        lines = remove_empty_lines(lines)

        # Merge lines
        lines = merge_lines(lines)
        # Remove empty lines again
        lines = remove_empty_lines(lines)
        store_lines_into_file(lines, fn)

