    5 VDU 6
   10 REM Master 128 DAAD loader. Set liveMask% for banks used by other software.
   20 REM Bits 0-3 exclude ROMs 4-7. Zero suits the tested Master ROM setup.
   30 liveMask%=0
   40 MODE 132:HIMEM=&7200
   50 ddbChan%=0:graphicsChan%=0:runChan%=0:checkChan%=0
   60 ON ERROR GOTO 900
   70 IF liveMask%<0 OR liveMask%>15 THEN PROCfail("Invalid live bank mask")
   80 DIM buffer% 255,verify% 255,control% 11,registers% 3,banks%(3)
   85 DIM scanBuffer% 511,gameNames$(30)
   90 PRINT "MASTER 128 DAAD"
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
  220 ddb$=game$+"DB":graphics$=game$+"GR"
  230 PRINT "Pair: ";ddb$;" + ";graphics$
  240 ddbChan%=OPENIN(ddb$)
  250 IF ddbChan%=0 THEN PROCfail("Cannot open DDB file")
  260 ddbSize%=EXT#ddbChan%
  270 IF ddbSize%<32 OR ddbSize%>65535 THEN PROCfail("Invalid DDB length")
  280 graphicsChan%=OPENIN(graphics$)
  290 IF graphicsChan%=0 THEN PROCfail("Cannot open graphics file")
  300 graphicsSize%=EXT#graphicsChan%
  310 IF graphicsSize%=0 THEN PROCfail("Empty graphics file")
  320 IF graphicsSize%>65535 THEN PROCfail("Graphics file too large")
  330 IF ddbSize%+graphicsSize%>bankCount%*16384 THEN PROCfail("Assets exceed unused RAM")
  340 IF ddbSize%+graphicsSize%>65535 THEN PROCfail("Combined assets exceed 65535 bytes")
  350 runChan%=OPENIN("DAADRUN")
  360 IF runChan%=0 THEN PROCfail("Cannot open DAADRUN - copy one language build here")
  370 runSize%=EXT#runChan%:CLOSE#runChan%:runChan%=0
  380 IF runSize%<1 OR runSize%>&4200 THEN PROCfail("Invalid DAADRUN length")
  390 PRINT "Loading and verifying..."
  400 mapCount%=0
  410 PROCload(ddbChan%,ddbSize%,0)
  420 PROCload(graphicsChan%,graphicsSize%,1)
  430 CLOSE#ddbChan%:ddbChan%=0
  440 CLOSE#graphicsChan%:graphicsChan%=0
  450 ?&7300=mapCount%:PROCword(&7301,ddbSize%)
  460 PROCword(&7303+7*mapCount%,graphicsSize%)
  470 PROCword(&7340,PAGE)
  480 ?&7342=1
  490 PROCmakeLaunch
  500 PRINT "Starting DAADRUN..."
  510 CALL &7200
  520 END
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
  986 IF runChan%<>0 THEN CLOSE#runChan%
  987 IF checkChan%<>0 THEN CLOSE#checkChan%
  988 PRINT "Load stopped; sideways RAM may contain partial data."
  990 END
  995 ENDPROC
 1000 DEF PROCload(channel%,size%,high%)
 1010 LOCAL i%,page%,remaining%,fileOffset%,part%,target%,record%
 1020 remaining%=size%:fileOffset%=0
 1030 IF high% THEN fileOffset%=ddbSize%
 1040 FOR i%=0 TO bankCount%-1
 1050 page%=i%:IF high% THEN page%=bankCount%-1-i%
 1060 part%=remaining%:IF part%>16384 THEN part%=16384
 1070 IF part%=0 THEN GOTO 1190
 1080 target%=0:IF high% THEN target%=16384-part%
 1090 IF mapCount%>=8 THEN PROCfail("Too many asset extents")
 1100 record%=&7303+7*mapCount%
 1110 PROCword(record%,fileOffset%)
 1120 record%?2=banks%(page%)
 1130 PROCword(record%+3,target%):PROCword(record%+5,part%)
 1140 PROCcopysegment(channel%,banks%(page%),target%,part%)
 1150 mapCount%=mapCount%+1
 1160 remaining%=remaining%-part%:fileOffset%=fileOffset%+part%
 1190 NEXT
 1200 IF remaining%<>0 THEN PROCfail("Asset placement failed")
 1210 ENDPROC
 1300 DEF PROCcopysegment(channel%,bank%,bankOffset%,length%)
 1310 LOCAL remaining%,target%,chunk%,i%
 1320 remaining%=length%:target%=bankOffset%
 1330 REPEAT
 1340 chunk%=remaining%:IF chunk%>256 THEN chunk%=256
 1350 FOR i%=0 TO chunk%-1
 1360 ?(buffer%+i%)=BGET#channel%
 1370 NEXT
 1380 PROCtransfer(&80,bank%,target%,chunk%,buffer%)
 1390 PROCtransfer(0,bank%,target%,chunk%,verify%)
 1400 FOR i%=0 TO chunk%-1
 1410 IF ?(verify%+i%)<>?(buffer%+i%) THEN PROCfail("RAM read-back mismatch")
 1420 NEXT
 1430 target%=target%+chunk%:remaining%=remaining%-chunk%
 1440 UNTIL remaining%=0
 1450 ENDPROC
 1500 DEF PROCtransfer(operation%,bank%,bankOffset%,length%,source%)
 1510 ?control%=operation%:!(control%+1)=source%
 1520 PROCword(control%+5,length%)
 1530 control%?7=bank%:PROCword(control%+8,&8000+bankOffset%)
 1540 A%=&42:X%=control% MOD 256:Y%=control% DIV 256:CALL &FFF1
 1550 ENDPROC
 1600 DEF PROCword(address%,value%)
 1610 ?address%=value% MOD 256:?(address%+1)=value% DIV 256
 1620 ENDPROC
 1700 DEF PROCosbyte(code%,inX%,inY%)
 1710 A%=code%:X%=inX%:Y%=inY%:C%=0
 1720 !registers%=USR(&FFF4)
 1730 X%=registers%?1:Y%=registers%?2
 1740 ENDPROC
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
  2200 checkChan%=OPENIN(game$+"GR")
  2210 IF checkChan%=0 THEN PRINT "Skipping ";game$;": missing GR":ENDPROC
  2220 checkSize%=EXT#checkChan%:CLOSE#checkChan%:checkChan%=0
  2230 IF checkSize%=0 THEN PRINT "Skipping ";game$;": empty GR":ENDPROC
  2240 IF gameCount%>=31 THEN PROCfail("Too many games on disk")
  2250 gameNames$(gameCount%)=game$:gameCount%=gameCount%+1
  2260 ENDPROC
  2300 DEF PROCsortGames
  2310 IF gameCount%<2 THEN ENDPROC
  2320 FOR i%=0 TO gameCount%-2
  2330 FOR j%=i%+1 TO gameCount%-1
  2340 IF gameNames$(j%)<gameNames$(i%) THEN temp$=gameNames$(i%):gameNames$(i%)=gameNames$(j%):gameNames$(j%)=temp$
  2350 NEXT:NEXT
  2360 ENDPROC
  2400 DEF PROCchooseGame
  2410 IF gameCount%=0 THEN PROCfail("No complete DB/GR games found")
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
 3020 REM Asset map &7300-&733C; original PAGE &7340; graphics flag &7342.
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
