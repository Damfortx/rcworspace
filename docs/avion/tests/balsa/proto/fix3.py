p="/tmp/rcworkshop-scratch/balsa/balsa_spec.md"; t=open(p).read()
def r(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a[:60]); t=t.replace(a,b)
r("Las dos R0 quedan pegadas cara con cara en Y = 0 y suman 6 mm.","Las dos R0 quedan pegadas cara con cara en Y = 0 y suman 6 mm. **R0 es la excepción**: va inclinada γ, pegada a tope contra el extremo oblicuo del alma, sin ranura del alma y sin pies; sus agujeros de varilla son redondos.")
r("En los 7 tipos sale entre −2,6° y +1,2° [P].","En los 7 tipos sale entre −2,6° y +1,2° [P]. En plantas `panels` tiene que caer entre el 25 % y el 35 % de cuerda en todas las estaciones; si no, `ok:false`.")
r("eje y paso de cables Ø 8 |","eje y paso de cables Ø 8. Sin motor (`none`): igual, sin taladros |")
open(p,"w").write(t)
