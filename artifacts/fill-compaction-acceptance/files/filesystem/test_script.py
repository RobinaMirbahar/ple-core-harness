import pint
ureg = pint.UnitRegistry()
try:
    pcf = ureg.pcf
    print("pcf exists:", pcf)
except Exception as e:
    print("pcf error:", e)
    # define pcf
    ureg.define('pcf = pound / foot**3')
    print("defined pcf:", 1 * ureg.pcf)
