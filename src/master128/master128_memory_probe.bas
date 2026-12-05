   10 REM Master 128 MODE 132 and sideways-RAM probe
   20 REM Default operation reports status without allocating pages. The optional test temporarily writes
   30 REM 16 bytes to one user-selected sideways-RAM bank and restores them.
   40 MODE 132
   50 DIM saved% 15
   60 DIM trial% 15
   70 DIM check% 15
   80 DIM control% 9
   85 DIM registers% 3
   90 testActive%=0
  100 ON ERROR GOTO 990
  110 PRINT "BBC MASTER 128 MEMORY PROBE"
  120 PRINT "MODE 132 selected (shadow MODE 4)."
  130 PROCosbyte(&84,0,0)
  140 PRINT "OSBYTE84 X=";X%;" Y=";Y%
  150 PRINT "PAGE=&";~PAGE;" HIMEM=&";~HIMEM
  155 PRINT "Press a key for RAM status."
  156 A$=GET$:CLS
  160 PRINT "Checking sideways RAM (&44)..."
  170 PROCosbyte(&44,0,0)
  180 ramMask%=X% AND 15
  190 PRINT "OSBYTE &44 returned bank mask: &";~ramMask%
  200 PROCosbyte(&45,0,0)
  210 dataMask%=X% AND 15
  215 ramCount%=0
  216 FOR bank%=4 TO 7
  217 IF (ramMask% AND 2^(bank%-4))<>0 THEN ramCount%=ramCount%+1
  218 NEXT
  219 PRINT "RAM pages: ";ramCount%;"  Bytes: ";ramCount%*16384
  220 PROCosbyte(&FC,0,&FF)
  230 languageRom%=X%
  240 PRINT
  250 PRINT "Sideways RAM status (OSBYTE &44):"
  260 FOR bank%=4 TO 7
  270 bit%=2^(bank%-4)
  280 PRINT "  ROM ";bank%;": ";
  290 IF (ramMask% AND bit%)=0 THEN PRINT "not RAM":GOTO 340
  300 IF (dataMask% AND bit%)<>0 THEN PRINT "RAM; pseudo-data"
  310 IF (dataMask% AND bit%)=0 THEN PRINT "RAM; not pseudo-data"
  320 IF bank%=languageRom% THEN PRINT "  current language; excluded"
  340 NEXT
  350 PRINT
  360 PRINT "OSBYTE &45 pseudo-data mask: &";~dataMask%
  370 PRINT "Current language ROM (OSBYTE &FC): ";languageRom%
  380 PRINT
  385 PRINT "Press a key for optional test settings."
  386 A$=GET$:CLS
  390 PRINT "Status check does not allocate pages."
  395 PRINT "All 4 pseudo pages: 65472 data bytes."
  400 PRINT "This probe doesn't test pseudo transfers."
  410 PRINT "Do not write to live banks or data."
  420 PRINT "Use *ROMS first; 255 below skips testing."
  430 PRINT
  435 IF ramMask%=0 THEN PRINT "No sideways RAM detected.":END
  440 INPUT "FS ROM ID 4-7; 0=other; 255=skip";fsRom%
  450 IF fsRom%=255 THEN PRINT "Write test skipped; bank status report is complete.":END
  460 IF fsRom%<>0 AND (fsRom%<4 OR fsRom%>7) THEN PRINT "Enter 0, 4-7, or 255.":GOTO 440
  470 eligibleMask%=ramMask%
  480 FOR bank%=4 TO 7
  485 bit%=2^(bank%-4)
  490 IF (dataMask% AND bit%)<>0 AND (eligibleMask% AND bit%)<>0 THEN eligibleMask%=eligibleMask%-bit%
  495 IF bank%=languageRom% AND (eligibleMask% AND bit%)<>0 THEN eligibleMask%=eligibleMask%-bit%
  500 IF bank%=fsRom% AND (eligibleMask% AND bit%)<>0 THEN eligibleMask%=eligibleMask%-bit%
  505 NEXT
  510 PRINT "Banks eligible for a temporary test: ";
  520 FOR bank%=4 TO 7
  530 IF (eligibleMask% AND 2^(bank%-4))<>0 THEN PRINT bank%;" ";
  540 NEXT
  550 PRINT
  560 IF eligibleMask%=0 THEN PRINT "No unused RAM bank is safe to test.":END
  570 INPUT "Bank to test (4-7), or 0=skip";bank%
  580 IF bank%=0 THEN PRINT "Write test skipped.":END
  590 IF bank%<4 OR bank%>7 OR (eligibleMask% AND 2^(bank%-4))=0 THEN PRINT "That bank is not eligible.":GOTO 570
  600 PRINT
  610 PRINT "Saves, tests, restores 16 bytes at &B000."
  620 PRINT "Power loss can prevent restoration."
  630 INPUT "Unused bank confirmed? (Y/N)";answer$
  640 IF LEFT$(answer$,1)<>"Y" AND LEFT$(answer$,1)<>"y" THEN PRINT "Write test skipped.":END
  650 PROCtransfer(0,bank%,saved%)
  660 testActive%=-1
  670 FOR i%=0 TO 15
  680 ?(trial%+i%)=(i%*29+bank%*17) MOD 256
  690 NEXT
  700 PROCtransfer(&80,bank%,trial%)
  710 PROCtransfer(0,bank%,check%)
  720 passed%=-1
  730 FOR i%=0 TO 15
  740 IF ?(check%+i%)<>(i%*29+bank%*17) MOD 256 THEN passed%=0
  750 NEXT
  760 PROCtransfer(&80,bank%,saved%)
  770 testActive%=0
  780 PROCtransfer(0,bank%,check%)
  790 restored%=-1
  800 FOR i%=0 TO 15
  810 IF ?(check%+i%)<>?(saved%+i%) THEN restored%=0
  820 NEXT
  830 IF passed% THEN PRINT "Bank ";bank%;": write/read test passed." ELSE PRINT "Bank ";bank%;": write/read test FAILED."
  840 IF restored% THEN PRINT "Original 16 bytes were restored and verified." ELSE PRINT "WARNING: original bytes did not verify; do not use this bank."
  850 PRINT "Probe complete."
  860 END
  870 DEF PROCtransfer(operation%,rom%,buffer%)
  880 ?control%=operation%
  890 !(control%+1)=buffer%
  900 ?(control%+5)=16
  910 ?(control%+6)=0
  920 ?(control%+7)=rom%
  930 ?(control%+8)=0
  940 ?(control%+9)=&B0
  950 A%=&42:X%=control% MOD 256:Y%=control% DIV 256:CALL &FFF1
  960 ENDPROC
  970 REM Error recovery attempts to restore the saved bank bytes if needed.
  980 REM Keep the handler below the procedure definitions for BASIC's parser.
  990 err%=ERR:erl%=ERL
 1000 ON ERROR OFF
 1010 IF testActive% THEN PROCtransfer(&80,bank%,saved%):PRINT "Attempted restoration of the saved 16 bytes."
 1020 PRINT "Stopped on BASIC error ";err%;" at line ";erl%
 1030 END
 1035 REM USR returns A, X, Y, flags in bytes 0, 1, 2, 3 of registers%.
 1040 DEF PROCosbyte(code%,inX%,inY%)
 1050 A%=code%:X%=inX%:Y%=inY%:C%=0
 1060 !registers%=USR(&FFF4)
 1070 A%=registers%?0:X%=registers%?1:Y%=registers%?2:C%=registers%?3
 1080 ENDPROC
