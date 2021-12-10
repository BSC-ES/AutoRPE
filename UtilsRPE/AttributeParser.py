import AutoRPE.UtilsRPE.BasicFunctions as BasicFunctions
import AutoRPE.UtilsRPE.MaskCreator as MaskCreator
import AutoRPE.UtilsRPE.VariablePrecision as VariablePrecision
import AutoRPE.UtilsRPE.RegexPattern as RegexPattern
import AutoRPE.UtilsRPE.Error as Error
import re


# Description: Given a string with declaration attributes separates the different attributes and
# gives back a list of attributes
# Input:
#       -attributes: string with attributes
# Output:
#       -attributes_list: list containing strings with the different attributes
def attribute_split(attributes):
    if not isinstance(attributes, str):
        return attributes
    attributes_list = replace_comma_outside_parenthesis_by_hashtag(attributes)
    attributes_list = [l.strip().replace("#", ",") for l in attributes_list.split(",")]
    return attributes_list


# Description: Given a list of attributes, this function returns the type of the variables
# Input: List of attributes
# Output: String with type
def attribute_type(attributes, variable=None):
    if isinstance(attributes, str):
        attributes = attribute_split(attributes)
    assert isinstance(attributes, list)
    possible_types = ["real", "integer", "type", "class", "char", "logical", "complex", "double precision",
                      "procedure",
                      "useintrinsic",
                      "public"]
    # Type specification is always the first attribute
    t0 = attributes[0]

    var_type = None
    for ty in possible_types:
        if t0.lower().find(ty) == 0:
            var_type = ty
            break
    if not var_type:
        return None

    if var_type in ["type", "class"]:
        # It may be the case in which it is a type declaration instead of a variable declaration of a type
        # This workaround is to discard this cases.
        if not t0.count("("):
            return None
        var_type = t0[t0.find("(") + 1:-1].strip()
    elif var_type == "public":
        return None
    elif var_type == "real":
        type_specifier = re.search(RegexPattern.precision_of_real_declaration, t0, re.I)
        if type_specifier:
            try:
                return VariablePrecision.lookup_table[type_specifier.group(3).lower()]
            except KeyError:
                raise Error.ExceptionNotManaged("Pleas add this type specifier into VariablePrecision.lookup_table: %s"
                                                % type_specifier)
        else:
            print("Type specifier not found in real variable " + variable + " declaration")
            return VariablePrecision.real_id['wp']
    else:
        pass
    return var_type.lower()


# Description: Given a list of attributes, this function returns the dimension of the variables
# Input: List of attributes
# Output: Integer with the number of dimensions
def attribute_dimension(attributes, variable):
    if isinstance(attributes, str):
        attributes = attribute_split(attributes)
    elif isinstance(attributes, list):
        pass
    else:
        raise AssertionError("Not a string nor a list, what it is?")
    dim = 0
    for att in attributes:
        if re.search(r"dimension\s*\(\*\)", att, re.I):
            dim = None
            break
        if att.lower().count("dimension"):
            dim = 1 + att.count(",")
            break
    if dim == 0:
        dim = variable.count(":")
        # TODO: Probably not the most robust solution to find the dimension
    if variable.count("="):
        variable = variable.split("=")[0].strip()
    if dim == 0 and variable.count("("):
        dim = variable.count(",") + 1

    return dim


# Description: Given a list of attributes, this function returns the intent of the variables
# Input: List of attributes
# Output: String with the intent of the variable, if intent is not specified the default is inout
def attribute_intent(attributes):
    if isinstance(attributes, str):
        attributes = attribute_split(attributes)
    elif isinstance(attributes, list):
        pass
    intent = "inout"
    for att in attributes:
        if att.lower().count("intent"):
            intent = att
            break
    if intent.count("("):
        intent = intent[intent.find("(") + 1:-1].strip().lower()
    return intent


# Description: Given a list of attributes, this function returns a boolean describing if the variable is optional
# Input: List of attributes
# Output: Boolean about optionality of variable
def attribute_is_optional(attributes):
    attributes = attribute_split(attributes)
    optional = False
    for att in attributes:
        if att.lower().count("optional"):
            optional = True
            break
    return optional


# Description: Given a list of attributes, this function returns a boolean describing if the variable is optional
# Input: List of attributes
# Output: Boolean about optionality of variable
def attribute_is_parameter(attributes):
    attributes = attribute_split(attributes)
    for att in attributes:
        if att.lower().count("parameter"):
            return True
    return False


# Description: Given a list of attributes, this function returns a boolean describing if the variable is allocatable
# Input: List of attributes
# Output: Boolean about if variable is allocatable
def attribute_is_allocatable(attributes):
    attributes = attribute_split(attributes)
    for att in attributes:
        if att.lower().count("allocatable"):
            return True
    return False


def attribute_is_pointer(attributes, variables):
    # Description: Given a list of attributes, check if pointer is among them
    # Input: List of attributes
    # Output: boolean
    if isinstance(attributes, str):
        attributes = attribute_split(attributes)
    assert isinstance(attributes, list)
    if "POINTER" in (a.upper() for a in attributes):
        pointed_object = attributes[0]
        if pointed_object.count("procedure"):
            pointed_object = pointed_object.replace("procedure", "")
            pointed_object = BasicFunctions.remove_outer_brackets(pointed_object)
        return pointed_object
    if variables.count("=>"):
        pointed_object = variables.split("=>")[1]
        return pointed_object.strip()
    return False


def parse_attributes(attributes, variables):
    if isinstance(attributes, str):
        attributes = attribute_split(attributes)
    assert isinstance(attributes, list)
    var_type = attribute_type(attributes, variables)
    dimension = attribute_dimension(attributes, variables)
    intent = attribute_intent(attributes)
    optional = attribute_is_optional(attributes)
    allocatable = attribute_is_allocatable(attributes)
    pointer = attribute_is_pointer(attributes, variables)
    parameter = attribute_is_parameter(attributes)
    return var_type, dimension, intent, optional, allocatable, pointer, parameter


# Description: given a string containing arguments, return a list with arguments
# Input: String with arguments
# Output: List with arguments
# TODO: If the string of arguments contains parenthesis, we should keep information about the dimensions.
# TODO: If the argument has a value declaration, we should get rid of this.
def get_variable_name(attributes):
    attributes = MaskCreator.remove_literals(attributes)
    attributes = replace_comma_outside_parenthesis_by_hashtag(attributes)
    attributes = [l.strip().replace("#", ",") for l in attributes.split(",")]
    attributes = [el[:el.find("(")] if el.count("(") else el for el in attributes]
    attributes = [el[:el.find("=")].strip() if el.count("=") else el for el in attributes]
    attributes = [item.replace(" ", "") for item in attributes]
    return attributes


## PRIVATE
def replace_comma_outside_parenthesis_by_hashtag(string):
    op = [i for i, x in enumerate(string) if x == "("]
    cp = [i for i, x in enumerate(string) if x == ")"]
    line = [c for c in string]
    for n in range(len(string)):
        # If comma index n is outside parenthesis (number of openings equal number of closings) substitute
        if string[n] == ",":
            if len([x for x in op if x <= n]) != len([x for x in cp if x < n]):
                line[n] = "#"
    string = "".join(line)
    return string
