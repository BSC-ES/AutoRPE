module types_mod

    implicit none

    integer, parameter :: sp = SELECTED_REAL_KIND(6,37)
    integer, parameter :: dp = SELECTED_REAL_KIND(13,300)

    type :: age_type
      integer :: years
      integer :: months
    end type age_type

    type :: size_type
        real(kind=dp) :: height
        real(kind=sp) :: weight
    end type size_type
  
    type :: person_type
      type(age_type) :: age
      character(len=20) :: name
      type(size_type) :: size 
    end type person_type
  end module types_mod