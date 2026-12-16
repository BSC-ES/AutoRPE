module function_mod

implicit none

real, parameter :: my_par = acos(-1.)

contains

subroutine simple_function(x, y, z)
    real, intent(in) :: x, y
    real, intent(out) :: z
    ! local
    real :: F, x_tmp, y_tmp, u
    ! functions
    F(u) = 10.0 * u  ! my statement function

    x_tmp = F(x)
    y_tmp = F(y)
    z = (x_tmp + y_tmp) * cos(my_par)
end subroutine simple_function

end module function_mod