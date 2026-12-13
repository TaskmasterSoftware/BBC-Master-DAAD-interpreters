     5 VDU 6
    10 REM BBC B+ 128 DAAD loader. Reserve one sideways RAM bank for DAADRUN.
    20 REM DAAD assets use the other free RAM banks; no Master OSWORD &42 calls.
    30 liveMask%=0
    40 MODE 7:HIMEM=&7A00
    50 ddbChan%=0:graphicsChan%=0:fontChan%=0:fontProbe%=0:runChan%=0
    60 lowChan%=0:entryChan%=0:xmesChan%=0:checkChan%=0
    70 ON ERROR GOTO 900
    80 IF liveMask%<0 OR liveMask%>15 THEN PROCfail("Invalid live bank mask")
    90 DIM buffer% 255,verify% 255,registers% 3,banks%(3),assetBanks%(3)
   100 DIM control% 12,scanBuffer% 511,gameNames$(30)
   105 PROCmakeHelpers
   110 PRINT "BBC B+ 128 DAAD"
   120 PROCosbyte(&83,0,0):IF X%+256*Y%>&2100 THEN PROCfail("DAAD low runtime needs RAM from &2100")
   130 PROCosbyte(&FC,0,&FF):languageRom%=X%
   140 bankCount%=0
   150 FOR bank%=4 TO 7
   160 IF (liveMask% AND 2^(bank%-4))=0 THEN PROCprobeBank(bank%)
   170 NEXT
   180 IF bankCount%<2 THEN bankCount%=0:PROCprobeBank(0):PROCprobeBank(1):PROCprobeBank(12):PROCprobeBank(13)
   220 IF bankCount%<2 THEN PROCfail("Need two free B+ sideways RAM banks")
   230 residentBank%=banks%(0):assetBankCount%=bankCount%-1
   240 FOR bankIndex%=0 TO assetBankCount%-1:assetBanks%(bankIndex%)=banks%(bankIndex%+1):NEXT
   250 ?&23FF=residentBank%
   260 PRINT "Free banks: ";bankCount%;" (1 interpreter, ";assetBankCount%;" assets)"
   270 PRINT "Choose profile: 1=V2+, 2=V3 text, 3=V3 raster"
   280 REPEAT:INPUT "Profile";profile%:UNTIL profile%>=1 AND profile%<=3
   290 OSCLI "DRIVE 0":OSCLI "DIR $"
   300 PROCdiscoverGames:PROCchooseGame
   310 ddb$=game$+"DB":graphics$=game$+"GR":font$="FONT":xmes$=game$+"XM"
   320 PRINT "Game ";game$;" / ";ddb$
   330 ddbChan%=OPENIN(ddb$):IF ddbChan%=0 THEN PROCfail("Cannot open DDB file")
   340 ddbSize%=EXT#ddbChan%:CLOSE#ddbChan%:ddbChan%=0:IF ddbSize%<32 OR ddbSize%>65535 THEN PROCfail("Invalid DDB length")
   350 graphicsSize%=0:graphicsPresent%=0:graphicsChan%=OPENIN(graphics$)
   360 IF graphicsChan%<>0 THEN graphicsPresent%=1:graphicsSize%=EXT#graphicsChan%:CLOSE#graphicsChan%:graphicsChan%=0
   370 IF graphicsPresent%<>0 AND graphicsSize%=0 THEN PROCfail("Empty GR file")
   380 IF profile%=1 AND graphicsPresent%=0 THEN PROCfail("V2+ requires a GR file")
   390 IF profile%=2 THEN graphicsSize%=0
   400 xmesSize%=0:IF profile%>1 THEN xmesChan%=OPENIN(xmes$)
   410 IF xmesChan%<>0 THEN xmesSize%=EXT#xmesChan%:CLOSE#xmesChan%:xmesChan%=0:IF xmesSize%<1 OR xmesSize%>65535 THEN PROCfail("Invalid XM length")
   430 fontSize%=0
   440 IF profile%>1 THEN fontChan%=OPENIN(font$):IF fontChan%=0 THEN PROCfail("V3 requires FONT")
   450 IF fontChan%<>0 THEN fontSize%=EXT#fontChan%:CLOSE#fontChan%:fontChan%=0:IF fontSize%<>2048 THEN PROCfail("FONT must be 2048 bytes")
   460 IF profile%>1 THEN fontProbe%=OPENIN(game$+"FN"):IF fontProbe%<>0 THEN PROCselectFont
   470 combinedSize%=ddbSize%+graphicsSize%+xmesSize%
   480 IF combinedSize%>65535 THEN PROCfail("Combined assets exceed 65535 bytes")
   490 IF combinedSize%>assetBankCount%*16384 THEN PROCfail("Assets exceed free sideways RAM")
   500 runChan%=OPENIN("DAADRUN"):IF runChan%=0 THEN PROCfail("Missing DAADRUN interpreter bank")
   510 runSize%=EXT#runChan%:CLOSE#runChan%:runChan%=0:IF runSize%<1 OR runSize%>16384 THEN PROCfail("DAADRUN must fit one 16K bank")
   520 lowChan%=OPENIN("DAADLOW"):IF lowChan%=0 THEN PROCfail("Missing DAADLOW runtime support")
   530 lowSize%=EXT#lowChan%:CLOSE#lowChan%:lowChan%=0
   540 IF lowSize%<1 OR lowSize%>766 THEN PROCfail("DAADLOW exceeds &2100-&23FD")
   550 entryChan%=OPENIN("DAADENT"):IF entryChan%=0 THEN PROCfail("Missing DAADENT entry stubs")
   560 entrySize%=EXT#entryChan%:CLOSE#entryChan%:entryChan%=0
   570 IF entrySize%<1 OR entrySize%>32 THEN PROCfail("DAADENT exceeds &0E00-&0E1F")
   580 PRINT "Loading and verifying banks..."
   590 runChan%=OPENIN("DAADRUN"):PROCloadProgram(runChan%,residentBank%,runSize%):CLOSE#runChan%:runChan%=0
   600 mapCount%=0:ddbChan%=OPENIN(ddb$):PROCloadFile(ddbChan%,0,ddbSize%):CLOSE#ddbChan%:ddbChan%=0
   610 IF graphicsSize%>0 THEN graphicsChan%=OPENIN(graphics$):PROCloadFile(graphicsChan%,ddbSize%,graphicsSize%):CLOSE#graphicsChan%:graphicsChan%=0
   620 IF xmesSize%>0 THEN xmesChan%=OPENIN(xmes$):PROCloadFile(xmesChan%,ddbSize%+graphicsSize%,xmesSize%):CLOSE#xmesChan%:xmesChan%=0
   630 IF profile%>1 THEN fontChan%=OPENIN(font$):PROCreadTo(fontChan%,&2400,2048):CLOSE#fontChan%:fontChan%=0
   640 ?&2D00=mapCount%:PROCword(&2D01,ddbSize%)
   700 PROCword(&2D03+7*mapCount%,graphicsSize%)
   710 IF profile%=1 THEN ?&2D40=1
   720 IF profile%=2 THEN ?&2D40=0
   730 IF profile%=3 THEN ?&2D40=0:IF graphicsSize%>0 THEN ?&2D40=1
   740 IF xmesSize%>0 THEN PROCword(&2D03+7*mapCount%+2*(?&2D40 AND 1),xmesSize%):?&2D40=?&2D40 OR 2
   750 PROCword(&2D41,PAGE)
   760 PROCmakeLaunch
   770 PRINT "Starting DAAD from sideways RAM..."
   780 CALL &2C00
   790 END
   900 erl%=ERL:ON ERROR OFF:REPORT:PRINT " at BASIC line ";erl%:PROCstop
   910 END
   920 DEF PROCfail(message$)
   930 PRINT message$:PROCstop
   940 ENDPROC
   950 DEF PROCstop
   960 ON ERROR OFF
   970 IF ddbChan%<>0 THEN CLOSE#ddbChan%
   980 IF graphicsChan%<>0 THEN CLOSE#graphicsChan%
   990 IF fontChan%<>0 THEN CLOSE#fontChan%
  1000 IF fontProbe%<>0 THEN CLOSE#fontProbe%
  1010 IF runChan%<>0 THEN CLOSE#runChan%
  1020 IF lowChan%<>0 THEN CLOSE#lowChan%
  1030 IF entryChan%<>0 THEN CLOSE#entryChan%
  1040 IF xmesChan%<>0 THEN CLOSE#xmesChan%
  1050 IF checkChan%<>0 THEN CLOSE#checkChan%
  1060 PRINT "Loader stopped; sideways RAM may contain partial data."
  1070 END
  1080 ENDPROC
  1100 DEF PROCloadProgram(channel%,bank%,size%)
  1110 LOCAL remaining%,target%,chunk%
  1120 remaining%=size%:target%=0
  1130 REPEAT
  1140 chunk%=remaining%:IF chunk%>256 THEN chunk%=256
  1150 PROCreadChunk(channel%,chunk%)
  1160 PROCtransfer(1,bank%,target%,chunk%,buffer%)
  1170 PROCtransfer(0,bank%,target%,chunk%,verify%)
  1180 PROCverifyChunk(chunk%)
  1190 target%=target%+chunk%:remaining%=remaining%-chunk%
  1200 UNTIL remaining%=0
  1210 ENDPROC
  1300 DEF PROCloadFile(channel%,base%,size%)
  1310 LOCAL remaining%,destination%,page%,bank%,bankOffset%,part%,record%
  1320 remaining%=size%:destination%=base%
  1330 REPEAT
  1340 page%=destination% DIV 16384:bankOffset%=destination% MOD 16384
  1350 IF page%>=assetBankCount% THEN PROCfail("Asset placement exceeds free banks")
  1360 bank%=assetBanks%(page%):part%=16384-bankOffset%:IF part%>remaining% THEN part%=remaining%
  1370 IF part%=0 OR mapCount%>=8 THEN PROCfail("Asset map is full")
  1380 record%=&2D03+7*mapCount%:PROCword(record%,destination%):record%?2=bank%
  1390 PROCword(record%+3,bankOffset%):PROCword(record%+5,part%)
  1400 PROCcopysegment(channel%,bank%,bankOffset%,part%)
  1410 mapCount%=mapCount%+1:destination%=destination%+part%:remaining%=remaining%-part%
  1420 UNTIL remaining%=0
  1430 ENDPROC
  1500 DEF PROCcopysegment(channel%,bank%,offset%,length%)
  1510 LOCAL remaining%,target%,chunk%
  1520 remaining%=length%:target%=offset%
  1530 REPEAT
  1540 chunk%=remaining%:IF chunk%>256 THEN chunk%=256
  1550 PROCreadChunk(channel%,chunk%)
  1560 PROCtransfer(1,bank%,target%,chunk%,buffer%)
  1570 PROCtransfer(0,bank%,target%,chunk%,verify%)
  1580 PROCverifyChunk(chunk%)
  1590 target%=target%+chunk%:remaining%=remaining%-chunk%
  1600 UNTIL remaining%=0
  1610 ENDPROC
  1700 DEF PROCreadChunk(channel%,length%)
  1710 PROCreadTo(channel%,buffer%,length%)
  1720 ENDPROC
  1740 DEF PROCreadTo(channel%,target%,length%)
  1750 ?&2D50=channel%:PROCword(&2D52,target%):PROCword(&2D56,length%):CALL readAddr%
  1760 ENDPROC
  1800 DEF PROCverifyChunk(length%)
  1810 PROCword(&2D52,buffer%):PROCword(&2D54,verify%):PROCword(&2D56,length%)
  1820 CALL verAddr%:IF ?&2D59<>0 THEN PROCfail("Sideways RAM read-back mismatch")
  1830 ENDPROC
  1900 DEF PROCtransfer(write%,bank%,offset%,length%,source%)
  1910 ?&2D50=write%:?&2D51=bank%
  1920 IF write% THEN PROCword(&2D52,source%):PROCword(&2D54,&8000+offset%)
  1930 IF write%=0 THEN PROCword(&2D52,&8000+offset%):PROCword(&2D54,source%)
  1940 PROCword(&2D56,length%):CALL xferAddr%
  1950 ENDPROC
  1970 DEF PROCprobeBank(bank%)
  1980 LOCAL saved%,toggled%
  1990 IF bank%=languageRom% OR bankCount%>=4 THEN ENDPROC
  1992 PROCtransfer(0,bank%,0,1,buffer%):saved%=?buffer%:toggled%=saved% EOR &55
  1994 ?buffer%=toggled%:PROCtransfer(1,bank%,0,1,buffer%)
  1996 PROCtransfer(0,bank%,0,1,verify%):?buffer%=saved%:PROCtransfer(1,bank%,0,1,buffer%)
  1998 IF ?verify%=toggled% THEN banks%(bankCount%)=bank%:bankCount%=bankCount%+1
  1999 ENDPROC
  2000 DEF PROCword(address%,value%)
  2010 ?address%=value% MOD 256:?(address%+1)=value% DIV 256
  2020 ENDPROC
  2100 DEF PROCosbyte(code%,inX%,inY%)
  2110 A%=code%:X%=inX%:Y%=inY%:C%=0:!registers%=USR(&FFF4)
  2120 X%=registers%?1:Y%=registers%?2
  2130 ENDPROC
  2200 DEF PROCselectFont
  2210 fontSize%=EXT#fontProbe%:CLOSE#fontProbe%:fontProbe%=0
  2220 IF fontSize%<>2048 THEN PROCfail("FN must be 2048 bytes")
  2230 font$=game$+"FN"
  2240 ENDPROC
  2300 DEF PROCdiscoverGames
  2310 PROCreadCatalogue:gameCount%=0:fileCount%=?(scanBuffer%+261) DIV 8
  2320 IF fileCount%>31 THEN PROCfail("Invalid DFS catalogue")
  2330 FOR fileIndex%=0 TO fileCount%-1:entry%=8+fileIndex%*8
  2340 IF (?(scanBuffer%+entry%+7) AND &7F)=ASC("$") THEN PROCcheckDatabase
  2350 NEXT
  2360 PROCsortGames
  2370 ENDPROC
  2400 DEF PROCcheckDatabase
  2410 fileName$=""
  2420 FOR charIndex%=0 TO 6:char%=?(scanBuffer%+entry%+charIndex%):IF char%<>32 THEN fileName$=fileName$+CHR$(char%)
  2430 NEXT
  2440 IF LEN(fileName$)<3 OR RIGHT$(fileName$,2)<>"DB" THEN ENDPROC
  2450 game$=LEFT$(fileName$,LEN(fileName$)-2):IF LEN(game$)<1 OR LEN(game$)>5 THEN ENDPROC
  2460 IF gameCount%>=31 THEN PROCfail("Too many games on disk")
  2470 gameNames$(gameCount%)=game$:gameCount%=gameCount%+1
  2480 ENDPROC
  2500 DEF PROCsortGames
  2510 IF gameCount%<2 THEN ENDPROC
  2520 FOR i%=0 TO gameCount%-2:FOR j%=i%+1 TO gameCount%-1
  2530 IF gameNames$(j%)<gameNames$(i%) THEN temp$=gameNames$(i%):gameNames$(i%)=gameNames$(j%):gameNames$(j%)=temp$
  2540 NEXT:NEXT
  2550 ENDPROC
  2600 DEF PROCchooseGame
  2610 IF gameCount%=0 THEN PROCfail("No game DB files found")
  2620 game$=gameNames$(0):IF gameCount%=1 THEN ENDPROC
  2630 PRINT "Games found:":FOR i%=0 TO gameCount%-1:PRINT i%+1;") ";gameNames$(i%):NEXT
  2640 REPEAT:INPUT "Select game number";choice$:choice%=VAL(choice$)
  2650 IF choice%<1 OR choice%>gameCount% THEN PRINT "Enter 1 to ";gameCount%
  2660 UNTIL choice%>=1 AND choice%<=gameCount%:game$=gameNames$(choice%-1)
  2670 ENDPROC
  2700 DEF PROCreadCatalogue
  2710 FOR sector%=0 TO 1
  2720 ?control%=0:!(control%+1)=scanBuffer%+sector%*256
  2730 ?(control%+5)=3:?(control%+6)=&53:?(control%+7)=0
  2740 ?(control%+8)=sector%:?(control%+9)=&21
  2750 A%=&7F:X%=control% MOD 256:Y%=control% DIV 256:CALL &FFF1
  2760 IF ?(control%+10)<>0 THEN PROCfail("Cannot read DFS catalogue")
  2770 NEXT
  2780 ENDPROC
  3000 DEF PROCmakeLaunch
  3010 REM Launcher &2C00; map &2D00; flags &2D40; saved PAGE &2D41.
  3020 FOR pass%=0 TO 2 STEP 2
  3030 P%=&2C00
  3040 [OPT pass%
  3050 .launch
  3060 CLD:TSX:STX &2D55
  3070 PHP:SEI:LDA &0202:STA &2D50:LDA &0203:STA &2D51
  3080 LDA #(failed MOD 256):STA &0202:LDA #(failed DIV 256):STA &0203:PLP
  3090 LDX #(loadlow MOD 256):LDY #(loadlow DIV 256):JSR &FFF7
  3100 LDX #(loadentry MOD 256):LDY #(loadentry DIV 256):JSR &FFF7
  3110 LDA &2D40:LDX #0:LDY #&2D:JSR &0E00
  3120 JMP finished
  3130 .failed
  3140 LDX &2D55:TXS:CLI:LDX #0
  3150 .errorchar
  3160 LDA failuremsg,X:BEQ finished:JSR &FFEE:INX:BNE errorchar
  3170 .finished
  3180 CLD:LDA #126:JSR &FFF4
  3190 PHP:SEI:LDA &2D50:STA &0202:LDA &2D51:STA &0203:PLP
  3192 LDA #&83:JSR &FFF4:STY &2D52:STX &70:LDA #&0E:STA &71:LDA #0:TAY
  3194 .clearws
  3195 STA (&70),Y:INY:BNE clearws:INC &71:LDA &71:CMP &2D52:BCC clearws
  3196 LDX #(tapecmd MOD 256):LDY #(tapecmd DIV 256):JSR &FFF7
  3197 LDX #(disccmd MOD 256):LDY #(disccmd DIV 256):JSR &FFF7
  3200 LDA &2D42:CMP #&30:BCS skippage:STA &71:LDA &2D41:STA &70:JSR emptyprog
  3205 .skippage
  3210 LDA #0:STA &70:LDA &2D52:STA &71:JSR emptyprog
  3220 LDX #(basiccmd MOD 256):LDY #(basiccmd DIV 256):JMP &FFF7
  3230 .emptyprog
  3240 LDY #0:LDA #13:STA (&70),Y:INY:LDA #&FF:STA (&70),Y:RTS
  3250 .loadlow
  3260 EQUS "LOAD DAADLOW 2100":EQUB 13
  3270 .loadentry
  3280 EQUS "LOAD DAADENT 0E00":EQUB 13
  3283 .tapecmd
  3284 EQUS "TAPE":EQUB 13
  3285 .disccmd
  3286 EQUS "DISC":EQUB 13
  3290 .basiccmd
  3300 EQUS "BASIC":EQUB 13
  3310 .failuremsg
  3320 EQUS "Load failed.":EQUB 13:EQUB 10:EQUB 0
  3330 ]
  3340 NEXT
  3350 IF P%>&2D00 THEN PROCfail("B+ launch code overlaps map")
  3360 ENDPROC
  3400 DEF PROCmakeHelpers
  3410 FOR pass%=0 TO 2 STEP 2
  3420 P%=&2E00
  3430 [OPT pass%
  3440 .transfer
  3450 PHP:SEI:CLD
  3460 LDA &70:PHA:LDA &71:PHA:LDA &72:PHA:LDA &73:PHA
  3470 LDA &F4:STA &2D58
  3480 LDA &2D52:STA &70:LDA &2D53:STA &71
  3490 LDA &2D54:STA &72:LDA &2D55:STA &73
  3500 LDA &2D51:STA &F4:STA &FE30:LDY #0
  3510 .copyLoop
  3520 LDA (&70),Y:STA (&72),Y
  3530 INC &70:BNE srcOk:INC &71
  3540 .srcOk
  3550 INC &72:BNE dstOk:INC &73
  3560 .dstOk
  3570 LDA &2D56:BNE decLow:DEC &2D57
  3580 .decLow
  3590 DEC &2D56:LDA &2D56:ORA &2D57:BNE copyLoop
  3600 LDA &2D58:STA &F4:STA &FE30
  3610 PLA:STA &73:PLA:STA &72:PLA:STA &71:PLA:STA &70
  3620 PLP:RTS
  3640 .verify
  3650 CLD:LDA #0:STA &2D59
  3660 LDA &70:PHA:LDA &71:PHA:LDA &72:PHA:LDA &73:PHA
  3670 LDA &2D52:STA &70:LDA &2D53:STA &71
  3680 LDA &2D54:STA &72:LDA &2D55:STA &73:LDY #0
  3690 .vLoop
  3700 LDA (&70),Y:CMP (&72),Y:BNE vBad
  3710 INC &70:BNE v1:INC &71
  3720 .v1
  3730 INC &72:BNE v2:INC &73
  3740 .v2
  3750 LDA &2D56:BNE v3:DEC &2D57
  3760 .v3
  3770 DEC &2D56:LDA &2D56:ORA &2D57:BNE vLoop
  3780 JMP vDone
  3790 .vBad
  3800 LDA #1:STA &2D59
  3810 .vDone
  3820 PLA:STA &73:PLA:STA &72:PLA:STA &71:PLA:STA &70:RTS
  3840 .readChunk
  3850 CLD:LDA &70:PHA:LDA &71:PHA
  3860 LDA &2D52:STA &70:LDA &2D53:STA &71
  3870 .rLoop
  3880 LDY &2D50:JSR &FFD7:LDY #0:STA (&70),Y
  3890 INC &70:BNE r1:INC &71
  3900 .r1
  3910 LDA &2D56:BNE r2:DEC &2D57
  3920 .r2
  3930 DEC &2D56:LDA &2D56:ORA &2D57:BNE rLoop
  3940 PLA:STA &71:PLA:STA &70:RTS
  3950 ]
  3960 NEXT
  3970 IF P%>&3000 THEN PROCfail("B+ helper code overlaps screen")
  3980 xferAddr%=transfer:verAddr%=verify:readAddr%=readChunk
  3990 ENDPROC
