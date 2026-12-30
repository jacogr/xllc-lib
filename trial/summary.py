# Copyright (c) 2026 xllc contributors
# SPDX-License-Identifier: MIT OR Apache-2.0
import statistics as st
d={}
for line in open('build/times.txt'):
 size,r,name,t=line.split()
 d.setdefault(size,{}).setdefault(name,[]).append(float(t))
for size,cases in d.items():
 for name,v in cases.items():
  ratios=[st.median(x/y for x,y in zip(v,cases[base])) for base in ['zebra','openssl','build/vector.so']]
  print(size,name,round(st.median(v),3),*(round(x,4) for x in ratios))
