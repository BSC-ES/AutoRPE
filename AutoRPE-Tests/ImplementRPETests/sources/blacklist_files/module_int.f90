module module_int
        implicit none

        public :: sum_int

contains
        subroutine sum_int(a, b)
                integer, intent(inout) :: a
                integer, intent(in)    :: b

                a = a + b
        end subroutine sum_int


end module module_int
