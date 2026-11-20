program main

  use simple_module
  implicit none

  type(custom_type) :: object1, object2

  ! Constructor call
  object1 = custom_type(0.0, 1.0, 10, "my_name")

  ! Function call to custom_start (matches real, real, integer)
  object2 = custom_type(x_val=1.0, y_val=2.0, i_val=5)

  ! Function call to custom_add (matches custom_type, real, real)
  object2 = custom_type(object2, y_add =20.0, x_add = 10.0)

  print*, "    1:"
  print *, object1%x, object1%y, object1%i, trim(object1%mssg)
  print*, "    2:"
  print *, object2%x, object2%y, object2%i, trim(object2%mssg)

end program main        
