10 defint a-z
20 dim a(__dim__)
30 i = 0 : o = 0 : x$ = "" : b = 0 : d = 0
40 st = 0 : ri = 0 : fa = 0
50 i = 0
60 read d
70 if d = -1 then 110
80 poke varptr(a(0)) + i, d
90 i = i + 1
100 goto 60
110 print "loaded "; i; " bytes. press enter to call..."
120 input x$
130 o = varptr(a(0))
140 call o
150 print "returned ok"
160 st = peek(varptr(a(0)) + __result__)
170 ri = peek(varptr(a(0)) + __result__ + 2) + 256! * peek(varptr(a(0)) + __result__ + 3)
180 fa = peek(varptr(a(0)) + __result__ + 4) + 256! * peek(varptr(a(0)) + __result__ + 5)
190 print "status="; st; " rising="; ri; " falling="; fa
200 end
