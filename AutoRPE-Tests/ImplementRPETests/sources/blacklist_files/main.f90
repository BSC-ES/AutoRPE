program main

        use module_real_dp
        use module_real
        use module_int

        implicit none

        real          :: x, y
        real(kind=dp) :: u, v
        integer       :: i, j

        x = 1.0
        y = 2.0
        u = 0.5_dp
        v = 2.5_dp
        i = 10
        j = 20

        call sum_real1(x, y)
        call sum_real2(u, v)
        call sum_int(i, j)

end program main
