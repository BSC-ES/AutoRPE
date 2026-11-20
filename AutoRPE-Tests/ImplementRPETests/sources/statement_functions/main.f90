program test_statement_functions

use function_mod

implicit none

real :: value, g, x, y

! another statement function:

g(x,y) = cos(my_par) * 10.0* (x + y)

print*, "This statement function result             for f(1,2) = ", g(1.,2.)

call simple_function(1.0, 2.0, value)
print*, "Result from statement function of module   for f(1,2) = ", value



end program test_statement_functions