from cynthia.eval.statistics import wilson,promote,paired_interval


def test_uncertainty_and_no_small_sample_promotion():
    lo,hi=wilson(200,200)
    assert lo<.5<hi and .45<lo<.46
    assert paired_interval([.5]*200)==[.5,.5]
    assert not promote({'games':100,'paired_seeds':True,'sides_swapped':True,'equal_compute':True,'crashes':0,'ci95_paired':[.6,.7]})
    assert not promote({'games':400,'paired_seeds':True,'sides_swapped':True,'equal_compute':False,'crashes':0,'ci95_paired':[.6,.7]})
