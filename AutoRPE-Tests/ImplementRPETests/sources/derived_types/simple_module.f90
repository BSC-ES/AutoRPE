MODULE simple_module

implicit none

TYPE custom_type
        real               :: x, y
        integer            :: i
        character(len=30)  :: mssg = "default message"
END TYPE custom_type


INTERFACE custom_type
        module procedure custom_start
        module procedure custom_add
END INTERFACE custom_type

contains

FUNCTION custom_start(x_val, y_val, i_val) result(SELF)
        real, intent(in)    :: x_val, y_val
        integer, intent(in) :: i_val
        type(custom_type)   :: SELF

        SELF%x = x_val * i_val
        SELF%y = y_val * i_val
        SELF%i = i_val
END FUNCTION custom_start


FUNCTION custom_add(obj, x_add, y_add) result(SELF)
        type(custom_type), intent(in) :: obj
        real, intent(in)              :: x_add, y_add
        type(custom_type)             :: SELF

        SELF = obj
        SELF%x = obj%x + x_add
        SELF%y = obj%y + y_add
END FUNCTION custom_add


END MODULE simple_module
