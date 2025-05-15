module module_real_dp
        implicit none

        public :: sum_real2

        integer, parameter :: dp = selected_real_kind(15, 307)

contains
        subroutine sum_real2(a, b)
                real(kind=dp), intent(inout) :: a
                real(dp), intent(in)    :: b

                a = a + b
        end subroutine sum_real2


end module module_real_dp
