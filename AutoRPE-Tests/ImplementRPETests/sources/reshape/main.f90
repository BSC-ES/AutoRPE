program main
  use kind_module

  implicit none

  ! These are the same vector, but one (vec1) works correctly and the other one (vec2) doesn't
  integer :: i, ki, kj
  real(dp), dimension(6) :: vec1 = (/ 1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp /)
  real(dp), dimension(6) :: vec2 = [1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp]
  real(dp), dimension(2,3) :: mat1
  real(dp), dimension(2,3) :: mat2
  real(dp), dimension(2,3) :: mat3
  real(dp), dimension(2,3) :: mat4
  real(dp), dimension(2,3) :: mat5

  mat1 = reshape(vec1, shape=[2,3])                              ! Simple reshape
  mat2 = reshape(vec2, shape=[2,3], order=[2,1])                 ! With order
  mat3 = reshape([1.0_dp, 2.0_dp], shape=[2,3], pad=[0.0_dp])    ! With padding
  mat4 = reshape( (/ 1.0_dp, 2.0_dp, 3.0_dp, 4.0_dp, 5.0_dp, 6.0_dp /), (/2, 3/), order= (/2,1/) ) ! this is what we have in oifs
  ki = 2
  kj = 3
  mat5 = reshape( (/ (1.0_dp + REAL(i, dp), i = 1, ki * kj)  /),  (/ ki, kj/)  ) 


  print *, 'mat1 =', mat1
  print *, 'mat2 =', mat2
  print *, 'mat3 =', mat3
  print *, 'mat4 =', mat4
  print *, 'mat5 =', mat5
end program main
