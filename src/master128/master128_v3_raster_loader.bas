    5 VDU 6
   10 REM BBC V3 raster loader. Copy DAADRUN, <game>DB, FONT and optional GR/FN/XM.
   20 REM FONT and <game>FN are 2048 raw glyph bytes; FN overrides FONT.
   30 liveMask%=0
   40 MODE 132:HIMEM=&7200
   50 ddbChan%=0:graphicsChan%=0:fontChan%=0:fontProbe%=0:runChan%=0:xmesChan%=0
   60 ON ERROR GOTO 900
   70 IF liveMask%<0 OR liveMask%>15 THEN PROCfail("Invalid live bank mask")
   80 DIM buffer% 255,verify% 255,control% 11,registers% 3,banks%(3)
   85 DIM scanBuffer% 511,gameNames$(30)
   90 PRINT "MASTER 128 DAAD V3 RASTER"
   95 PROCosbyte(&83,0,0):IF X%+256*Y%>&0E00 THEN PROCfail("DAADRUN needs free RAM at &0E00")
  100 PROCosbyte(&44,0,0):ramMask%=X% AND 15
  110 PROCosbyte(&45,0,0):dataMask%=X% AND 15
  120 PROCosbyte(&FC,0,&FF):languageRom%=X%
  130 eligibleMask%=ramMask% AND (NOT dataMask%) AND (NOT liveMask%) AND 15
  140 IF languageRom%>=4 AND languageRom%<=7 THEN eligibleMask%=eligibleMask% AND (NOT 2^(languageRom%-4))
  150 bankCount%=0
  160 FOR bank%=4 TO 7
  170 IF (eligibleMask% AND 2^(bank%-4))<>0 THEN banks%(bankCount%)=bank%:bankCount%=bankCount%+1
  180 NEXT
  190 IF bankCount%=0 THEN PROCfail("No unused sideways RAM banks")
  195 OSCLI "DRIVE 0":OSCLI "DIR $"
  200 PROCdiscoverGames:PROCchooseGame
  220 ddb$=game$+"DB":graphics$=game$+"GR":font$="FONT":xmes$=game$+"XM"
  230 ddbChan%=OPENIN(ddb$)
  240 IF ddbChan%=0 THEN PROCfail("Cannot open DDB file")
  250 ddbSize%=EXT#ddbChan%
  260 IF ddbSize%<32 OR ddbSize%>65535 THEN PROCfail("Invalid DDB length")
  270 fontChan%=OPENIN(font$)
  280 IF fontChan%=0 THEN PROCfail("Cannot open FONT file")
  290 fontSize%=EXT#fontChan%
  300 IF fontSize%<>2048 THEN PROCfail("FONT must be exactly 2048 bytes")
  310 fontProbe%=OPENIN(game$+"FN")
  311 IF fontProbe%<>0 THEN PROCselectFont
  312 graphicsChan%=OPENIN(graphics$)
  313 graphicsSize%=0
  314 IF graphicsChan%<>0 THEN graphicsSize%=EXT#graphicsChan%
  315 IF graphicsChan%<>0 AND graphicsSize%=0 THEN PROCfail("Empty graphics file")
  316 xmesChan%=OPENIN(xmes$):xmesSize%=0
  317 IF xmesChan%<>0 THEN xmesSize%=EXT#xmesChan%
  318 IF xmesChan%<>0 AND (xmesSize%<1 OR xmesSize%>65535) THEN PROCfail("Invalid XM length")
  320 IF ddbSize%+graphicsSize%+xmesSize%>65535 THEN PROCfail("Combined assets exceed 65535 bytes")
  330 IF ddbSize%+graphicsSize%+xmesSize%>bankCount%*16384 THEN PROCfail("Assets exceed unused RAM")
  340 runChan%=OPENIN("DAADRUN")
  350 IF runChan%=0 THEN PROCfail("Cannot open DAADRUN - copy a V3 raster build here")
  360 runSize%=EXT#runChan%:CLOSE#runChan%:runChan%=0
  370 IF runSize%<1 OR runSize%>&4200 THEN PROCfail("Invalid DAADRUN length")
  380 PRINT "Loading and verifying..."
  390 mapCount%=0
  400 PROCloadfile(ddbChan%,0,ddbSize%)
  410 IF graphicsChan%<>0 AND graphicsSize%>0 THEN PROCloadfile(graphicsChan%,ddbSize%,graphicsSize%)
  420 IF xmesSize%>0 THEN PROCloadfile(xmesChan%,ddbSize%+graphicsSize%,xmesSize%)
  430 FOR i%=0 TO 2047
  440 ?(&7800+i%)=BGET#fontChan%
  450 NEXT
  460 CLOSE#ddbChan%:ddbChan%=0
  470 IF graphicsChan%<>0 THEN CLOSE#graphicsChan%:graphicsChan%=0
  480 CLOSE#fontChan%:fontChan%=0
  485 IF xmesChan%<>0 THEN CLOSE#xmesChan%:xmesChan%=0
  490 ?&7300=mapCount%:PROCword(&7301,ddbSize%)
  500 PROCword(&7340,PAGE):?&7342=0
  505 IF graphicsSize%>0 THEN ?&7342=1:PROCword(&7303+7*mapCount%,graphicsSize%)
  510 IF xmesSize%>0 THEN PROCword(&7303+7*mapCount%+2*?&7342,xmesSize%):?&7342=?&7342 OR 2
  520 PROCmakeLaunch
  530 PRINT "Starting DAADRUN..."
  540 CALL &7200
  550 END
  900 erl%=ERL:ON ERROR OFF
  910 REPORT:PRINT " at BASIC line ";erl%
  920 PROCstop
  930 END
  940 DEF PROCfail(message$)
  950 PRINT message$
  960 PROCstop
  970 ENDPROC
  980 DEF PROCstop
  981 ON ERROR OFF
  982 IF ddbChan%<>0 THEN CLOSE#ddbChan%
  984 IF graphicsChan%<>0 THEN CLOSE#graphicsChan%
  986 IF fontChan%<>0 THEN CLOSE#fontChan%
  987 IF fontProbe%<>0 THEN CLOSE#fontProbe%
  988 IF runChan%<>0 THEN CLOSE#runChan%
  989 IF xmesChan%<>0 THEN CLOSE#xmesChan%
  990 PRINT "Load stopped; sideways RAM may contain partial data."
  995 END
 1000 DEF PROCloadfile(channel%,base%,size%)
 1010 LOCAL remaining%,destination%,page%,bank%,bankOffset%,part%,record%
 1020 remaining%=size%:destination%=base%
 1030 REPEAT
 1040 page%=destination% DIV 16384:bankOffset%=destination% MOD 16384
 1050 IF page%>=bankCount% THEN PROCfail("Asset placement exceeds unused RAM")
 1060 bank%=banks%(page%):part%=16384-bankOffset%
 1070 IF part%>remaining% THEN part%=remaining%
 1080 IF part%=0 THEN PROCfail("Empty asset extent")
 1090 IF mapCount%>=8 THEN PROCfail("Too many asset extents")
 1100 record%=&7303+7*mapCount%
 1110 PROCword(record%,destination%):record%?2=bank%
 1120 PROCword(record%+3,bankOffset%):PROCword(record%+5,part%)
 1130 PROCcopysegment(channel%,bank%,bankOffset%,part%)
 1140 mapCount%=mapCount%+1:destination%=destination%+part%
 1150 remaining%=remaining%-part%
 1160 UNTIL remaining%=0
 1170 ENDPROC
 1200 DEF PROCcopysegment(channel%,bank%,bankOffset%,length%)
 1210 LOCAL remaining%,target%,chunk%,i%
 1220 remaining%=length%:target%=bankOffset%
 1230 REPEAT
 1240 chunk%=remaining%:IF chunk%>256 THEN chunk%=256
 1250 FOR i%=0 TO chunk%-1
 1260 ?(buffer%+i%)=BGET#channel%
 1270 NEXT
 1280 PROCtransfer(&80,bank%,target%,chunk%,buffer%)
 1290 PROCtransfer(0,bank%,target%,chunk%,verify%)
 1300 FOR i%=0 TO chunk%-1
 1310 IF ?(verify%+i%)<>?(buffer%+i%) THEN PROCfail("RAM read-back mismatch")
 1320 NEXT
 1330 target%=target%+chunk%:remaining%=remaining%-chunk%
 1340 UNTIL remaining%=0
 1350 ENDPROC
 1400 DEF PROCtransfer(operation%,bank%,bankOffset%,length%,source%)
 1410 ?control%=operation%:!(control%+1)=source%
 1420 PROCword(control%+5,length%)
 1430 control%?7=bank%:PROCword(control%+8,&8000+bankOffset%)
 1440 A%=&42:X%=control% MOD 256:Y%=control% DIV 256:CALL &FFF1
 1450 ENDPROC
 1500 DEF PROCword(address%,value%)
 1510 ?address%=value% MOD 256:?(address%+1)=value% DIV 256
 1520 ENDPROC
 1600 DEF PROCosbyte(code%,inX%,inY%)
 1610 A%=code%:X%=inX%:Y%=inY%:C%=0
 1620 !registers%=USR(&FFF4)
 1630 X%=registers%?1:Y%=registers%?2
 1640 ENDPROC
  1800 DEF PROCselectFont
  1810 fontSize%=EXT#fontProbe%
  1820 IF fontSize%<>2048 THEN PROCfail("FN must be exactly 2048 bytes")
  1830 CLOSE#fontChan%
  1840 fontChan%=fontProbe%:fontProbe%=0:font$=game$+"FN"
  1850 ENDPROC
  2000 DEF PROCdiscoverGames
  2010 PROCreadCatalogue:gameCount%=0
  2020 fileCount%=?(scanBuffer%+261) DIV 8
  2030 IF fileCount%>31 THEN PROCfail("Invalid DFS catalogue")
  2040 FOR fileIndex%=0 TO fileCount%-1
  2050 entry%=8+fileIndex%*8
  2060 IF (?(scanBuffer%+entry%+7) AND &7F)=ASC("$") THEN PROCcheckDatabase
  2070 NEXT
  2080 PROCsortGames
  2090 ENDPROC
  2100 DEF PROCcheckDatabase
  2110 fileName$=""
  2120 FOR charIndex%=0 TO 6
  2130 char%=?(scanBuffer%+entry%+charIndex%)
  2140 IF char%<>32 THEN fileName$=fileName$+CHR$(char%)
  2150 NEXT
  2160 IF LEN(fileName$)<3 THEN ENDPROC
  2170 IF RIGHT$(fileName$,2)<>"DB" THEN ENDPROC
  2180 game$=LEFT$(fileName$,LEN(fileName$)-2)
  2190 IF LEN(game$)<1 OR LEN(game$)>5 THEN ENDPROC
  2200 IF gameCount%>=31 THEN PROCfail("Too many games on disk")
  2210 gameNames$(gameCount%)=game$:gameCount%=gameCount%+1
  2220 ENDPROC
  2300 DEF PROCsortGames
  2310 IF gameCount%<2 THEN ENDPROC
  2320 FOR i%=0 TO gameCount%-2
  2330 FOR j%=i%+1 TO gameCount%-1
  2340 IF gameNames$(j%)<gameNames$(i%) THEN temp$=gameNames$(i%):gameNames$(i%)=gameNames$(j%):gameNames$(j%)=temp$
  2350 NEXT:NEXT
  2360 ENDPROC
  2400 DEF PROCchooseGame
  2410 IF gameCount%=0 THEN PROCfail("No game DB files found")
  2420 game$=gameNames$(0)
  2430 IF gameCount%=1 THEN ENDPROC
  2440 PRINT "Games found:"
  2450 FOR menuIndex%=0 TO gameCount%-1
  2460 PRINT menuIndex%+1;") ";gameNames$(menuIndex%)
  2470 NEXT
  2480 REPEAT
  2490 INPUT "Select game number";choice$
  2500 choice%=VAL(choice$)
  2510 IF choice%<1 OR choice%>gameCount% THEN PRINT "Enter 1 to ";gameCount%
  2520 UNTIL choice%>=1 AND choice%<=gameCount%
  2530 game$=gameNames$(choice%-1)
  2540 ENDPROC
  2600 DEF PROCreadCatalogue
  2610 FOR sector%=0 TO 1
  2620 ?control%=0:!(control%+1)=scanBuffer%+sector%*256
  2630 ?(control%+5)=3:?(control%+6)=&53
  2640 ?(control%+7)=0:?(control%+8)=sector%:?(control%+9)=&21
  2650 A%=&7F:X%=control% MOD 256:Y%=control% DIV 256:CALL &FFF1
  2660 IF ?(control%+10)<>0 THEN PROCfail("Cannot read DFS catalogue")
  2670 NEXT
  2680 ENDPROC
 3000 DEF PROCmakeLaunch
 3010 REM Protected launch code &7200-&72EF; saved BRKV/SP at &72F0-&72F2.
 3020 REM Combined DDB/GR extents at &7300; original PAGE at &7340.
 3030 FOR pass%=0 TO 2 STEP 2
 3040 P%=&7200
 3050 [OPT pass%
 3060 .launch
 3070 CLD
 3080 TSX
 3090 STX &72F2
 3100 PHP
 3110 SEI
 3120 LDA &0202
 3130 STA &72F0
 3140 LDA &0203
 3150 STA &72F1
 3160 LDA #(failed MOD 256)
 3170 STA &0202
 3180 LDA #(failed DIV 256)
 3190 STA &0203
 3200 PLP
 3210 LDX #(loadcmd MOD 256)
 3220 LDY #(loadcmd DIV 256)
 3230 JSR &FFF7
 3240 LDA &7342
 3250 LDX #0
 3260 LDY #&73
 3270 JSR &0E00
 3280 JMP finished
 3290 .failed
 3300 LDX &72F2
 3310 TXS
 3320 CLI
 3330 LDX #0
 3340 .errorchar
 3350 LDA failuremsg,X
 3360 BEQ finished
 3370 JSR &FFEE
 3380 INX
 3390 BNE errorchar
 3400 .finished
 3402 CLD
 3404 LDA #126
 3406 JSR &FFF4
 3410 PHP
 3420 SEI
 3430 LDA &72F0
 3440 STA &0202
 3450 LDA &72F1
 3460 STA &0203
 3470 PLP
 3480 LDA &7340
 3490 STA &70
 3500 LDA &7341
 3510 STA &71
 3520 JSR emptyprog
 3530 LDA #&83
 3540 LDX #0
 3550 LDY #0
 3560 JSR &FFF4
 3570 STX &70
 3580 STY &71
 3590 JSR emptyprog
 3600 LDX #(basiccmd MOD 256)
 3610 LDY #(basiccmd DIV 256)
 3620 JMP &FFF7
 3630 .emptyprog
 3640 LDY #0
 3650 LDA #13
 3660 STA (&70),Y
 3670 INY
 3680 LDA #&FF
 3690 STA (&70),Y
 3700 RTS
 3710 .loadcmd
 3720 EQUS "LOAD DAADRUN 0E00"
 3730 EQUB 13
 3740 .basiccmd
 3750 EQUS "BASIC"
 3760 EQUB 13
 3770 .failuremsg
 3780 EQUS "DAADRUN load/run failed."
 3790 EQUB 13
 3792 EQUB 10
 3794 EQUB 0
 3800 ]
 3810 NEXT
 3820 IF P%>&72F0 THEN PROCfail("Launch code too large")
 3830 ENDPROC
