module module_real
        implicit none

        public :: sum_real1

contains
        subroutine sum_real1(a, b)
                real, intent(inout) :: a
                real, intent(in)    :: b

                a = a + b
        end subroutine sum_real1


end module module_real
