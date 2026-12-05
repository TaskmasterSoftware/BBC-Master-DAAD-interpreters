   10 REM Master 128 DAAD asset loader prototype
   20 REM DDB loads low-to-high; BBCG/BDG loads high-to-low in sideways RAM.
   30 MODE 132
   40 HIMEM=&7800
   50 DIM buffer% 255
   55 DIM verify% 255
   60 DIM control% 9
   70 DIM registers% 3
   75 DIM ddbHeader% 59
   76 DIM tokenData% 1023
   77 DIM locationData% 1023
   78 DIM connectionData% 511
   79 DIM nativeMap% 60
   80 DIM banks%(3)
   90 DIM mapKind%(7)
  100 DIM mapFileOffset%(7)
  110 DIM mapBank%(7)
  120 DIM mapBankOffset%(7)
  130 DIM mapLength%(7)
  135 ddbChan%=0:graphicsChan%=0
  140 ON ERROR GOTO 900
  150 PRINT "MASTER 128 DAAD ASSET LOADER"
  160 PRINT "MODE 132; font slot reserved at &7800."
  170 PRINT "Main RAM from PAGE to &77FF: &";~(HIMEM-PAGE)
  180 PROCosbyte(&44,0,0):ramMask%=X% AND 15
  190 PROCosbyte(&45,0,0):dataMask%=X% AND 15
  200 PROCosbyte(&FC,0,&FF):languageRom%=X%
  210 eligibleMask%=ramMask% AND (NOT dataMask%) AND 15
  220 IF languageRom%>=4 AND languageRom%<=7 THEN eligibleMask%=eligibleMask% AND (NOT 2^(languageRom%-4))
  230 PRINT "RAM mask: &";~ramMask%;"  Pseudo-data: &";~dataMask%
  240 PRINT "Language ROM: ";languageRom%
  245 PRINT "Mask bits 0-3 correspond to ROMs 4-7."
  246 PRINT "Include filing system and live code."
  250 INPUT "Live FS/code mask (decimal 0-15)";usedMask%
  260 IF usedMask%<0 OR usedMask%>15 THEN PRINT "Enter a value from 0 to 15.":GOTO 250
  270 eligibleMask%=eligibleMask% AND (NOT usedMask%) AND 15
  280 bankCount%=0
  290 FOR bank%=4 TO 7
  300 bit%=2^(bank%-4)
  310 IF (eligibleMask% AND bit%)<>0 THEN banks%(bankCount%)=bank%:bankCount%=bankCount%+1
  320 NEXT
  330 IF bankCount%=0 THEN PRINT "No eligible sideways-RAM banks.":END
  340 PRINT "Eligible banks: ";
  350 FOR page%=0 TO bankCount%-1
  360 PRINT banks%(page%);" ";
  370 NEXT
  380 PRINT
  390 INPUT "DDB file name";ddb$
  400 ddbChan%=OPENIN(ddb$)
  410 IF ddbChan%=0 THEN PRINT "Cannot open DDB file.":END
  420 ddbSize%=EXT#ddbChan%
   430 INPUT "BBCG/BDG file name (blank if none)";graphics$
   440 graphicsChan%=0:graphicsSize%=0
   450 IF graphics$<>"" THEN graphicsChan%=OPENIN(graphics$)
   455 IF graphics$<>"" AND graphicsChan%=0 THEN CLOSE#ddbChan%:PRINT "Cannot open graphics file.":END
   460 IF graphicsChan%<>0 THEN graphicsSize%=EXT#graphicsChan%
  470 IF ddbSize%>65535 OR graphicsSize%>65535 THEN CLOSE#ddbChan%
  471 IF (ddbSize%>65535 OR graphicsSize%>65535) AND graphicsChan%<>0 THEN CLOSE#graphicsChan%
  472 IF ddbSize%>65535 OR graphicsSize%>65535 THEN PRINT "Each asset must be at most 65535 bytes.":END
  480 IF ddbSize%+graphicsSize%>bankCount%*16384 THEN CLOSE#ddbChan%
  481 IF ddbSize%+graphicsSize%>bankCount%*16384 AND graphicsChan%<>0 THEN CLOSE#graphicsChan%
  482 IF ddbSize%+graphicsSize%>bankCount%*16384 THEN PRINT "Assets exceed eligible-bank capacity.":END
  483 IF ddbSize%+graphicsSize%>65535 THEN CLOSE#ddbChan%
  484 IF ddbSize%+graphicsSize%>65535 AND graphicsChan%<>0 THEN CLOSE#graphicsChan%
  485 IF ddbSize%+graphicsSize%>65535 THEN PRINT "Combined native assets exceed the addressable file range.":END
  490 PRINT "DDB bytes: ";ddbSize%;"  Graphics bytes: ";graphicsSize%
  500 PRINT "DDB will grow up from the low bank end."
  510 PRINT "Graphics will grow down from the high bank end."
  520 PRINT "Existing bytes in eligible banks will be overwritten."
  525 PRINT "Every chunk will be read back and compared."
  530 INPUT "Proceed with loading? (Y/N)";answer$
  540 IF LEFT$(answer$,1)<>"Y" AND LEFT$(answer$,1)<>"y" THEN CLOSE#ddbChan%
  541 IF LEFT$(answer$,1)<>"Y" AND LEFT$(answer$,1)<>"y" AND graphicsChan%<>0 THEN CLOSE#graphicsChan%
  542 IF LEFT$(answer$,1)<>"Y" AND LEFT$(answer$,1)<>"y" THEN END
  550 mapCount%=0
  560 PROCloadlow(ddbChan%,ddbSize%)
  570 PROCloadhigh(graphicsChan%,graphicsSize%)
  580 CLOSE#ddbChan%:ddbChan%=0
   590 IF graphicsChan%<>0 THEN CLOSE#graphicsChan%:graphicsChan%=0
  600 PRINT
  610 PRINT "Loaded file ranges (file, offset, ROM, RAM offset, bytes):"
  620 FOR i%=0 TO mapCount%-1
  630 IF mapKind%(i%)=0 THEN PRINT "DDB "; ELSE PRINT "BDG ";
  640 PRINT mapFileOffset%(i%);" ";mapBank%(i%);" &";~mapBankOffset%(i%);" ";mapLength%(i%)
  650 NEXT
  660 PRINT "Load complete; map is retained in loader variables."
  665 PRINT "All transferred chunks passed read-back verification."
  666 PROCinspectDDB
   667 PROCbuildNativeMap
   668 PRINT "Native map block: &";~nativeMap%;" to &";~(nativeMap%+60)
  6685 A%=0:IF graphicsSize%>0 THEN A%=1
   669 PRINT "Native smoke launch (after copying interpreter):"
   670 PRINT "*LOAD DAADRUN 0E00"
   671 PRINT "A%=";A%;":X%=";nativeMap% MOD 256;":Y%=";nativeMap% DIV 256
   672 PRINT "CALL &0E00,A%,X%,Y%"
   673 PRINT "Spectrum DDB v1-v3; banked token text."
   674 PRINT "Process 0 controls parsing and game loop."
   675 END
  680 DEF PROCloadlow(channel%,size%)
  690 LOCAL page%,remaining%,fileOffset%,part%
  700 remaining%=size%:fileOffset%=0
  710 FOR page%=0 TO bankCount%-1
  720 part%=0
  725 IF remaining%>0 THEN part%=remaining%
  727 IF part%>16384 THEN part%=16384
  730 IF remaining%>0 THEN PROCrecord(0,fileOffset%,banks%(page%),0,part%):PROCcopysegment(channel%,banks%(page%),0,part%):remaining%=remaining%-part%:fileOffset%=fileOffset%+part%
  740 NEXT
  750 IF remaining%<>0 THEN ERROR 255,"DDB placement failed"
  760 ENDPROC
  770 DEF PROCloadhigh(channel%,size%)
  780 LOCAL page%,remaining%,fileOffset%,part%,target%
  790 remaining%=size%:fileOffset%=0
  800 FOR page%=bankCount%-1 TO 0 STEP -1
  810 part%=0
  815 IF remaining%>0 THEN part%=remaining%
  817 IF part%>16384 THEN part%=16384
  820 IF remaining%>0 THEN target%=16384-part%:PROCrecord(1,fileOffset%,banks%(page%),target%,part%):PROCcopysegment(channel%,banks%(page%),target%,part%):remaining%=remaining%-part%:fileOffset%=fileOffset%+part%
  830 NEXT
  840 IF remaining%<>0 THEN ERROR 255,"Graphics placement failed"
  850 ENDPROC
  860 DEF PROCrecord(kind%,fileOffset%,bank%,bankOffset%,length%)
  870 mapKind%(mapCount%)=kind%:mapFileOffset%(mapCount%)=fileOffset%
  880 mapBank%(mapCount%)=bank%:mapBankOffset%(mapCount%)=bankOffset%:mapLength%(mapCount%)=length%
  890 mapCount%=mapCount%+1
  895 ENDPROC
  900 err%=ERR:erl%=ERL
  910 ON ERROR OFF
  915 PRINT "Original error at BASIC line ";erl%;" (error ";err%;")."
  920 IF ddbChan%<>0 THEN CLOSE#ddbChan%
  930 IF graphicsChan%<>0 THEN CLOSE#graphicsChan%
  950 PRINT "A failed load may have left partial data in sideways RAM."
  960 END
  970 DEF PROCcopysegment(channel%,bank%,bankOffset%,length%)
  980 LOCAL remaining%,target%,chunk%,i%
  990 remaining%=length%:target%=bankOffset%
 1000 REPEAT
 1010 chunk%=remaining%:IF chunk%>256 THEN chunk%=256
 1020 FOR i%=0 TO chunk%-1
 1030 ?(buffer%+i%)=BGET#channel%
 1040 NEXT
 1050 PROCtransfer(&80,bank%,target%,chunk%,buffer%)
 1055 PROCtransfer(0,bank%,target%,chunk%,verify%)
 1057 FOR i%=0 TO chunk%-1
 1058 IF ?(verify%+i%)<>?(buffer%+i%) THEN ERROR 255,"Sideways-RAM read-back mismatch"
 1059 NEXT
 1060 target%=target%+chunk%:remaining%=remaining%-chunk%
 1070 UNTIL remaining%=0
 1080 ENDPROC
 1090 DEF PROCtransfer(operation%,bank%,bankOffset%,length%,source%)
 1105 ?control%=operation%
  1110 !(control%+1)=source%
 1120 ?(control%+5)=length% MOD 256
 1130 ?(control%+6)=length% DIV 256
 1140 ?(control%+7)=bank%
 1150 address%=&8000+bankOffset%
 1160 ?(control%+8)=address% MOD 256
 1170 ?(control%+9)=address% DIV 256
 1180 A%=&42:X%=control% MOD 256:Y%=control% DIV 256:CALL &FFF1
 1190 ENDPROC
 1200 DEF PROCosbyte(code%,inX%,inY%)
 1210 A%=code%:X%=inX%:Y%=inY%:C%=0
 1220 !registers%=USR(&FFF4)
 1230 A%=registers%?0:X%=registers%?1:Y%=registers%?2:C%=registers%?3
 1240 ENDPROC
 1250 DEF PROCreadfile(kind%,fileOffset%,length%,destination%)
 1260 LOCAL needed%,destOffset%,i%,within%,part%,bankOffset%
 1270 needed%=length%:destOffset%=0
 1280 FOR i%=0 TO mapCount%-1
 1285 IF needed%=0 THEN GOTO 1350
 1290 IF mapKind%(i%)<>kind% THEN GOTO 1350
 1300 IF fileOffset%<mapFileOffset%(i%) OR fileOffset%>=mapFileOffset%(i%)+mapLength%(i%) THEN GOTO 1350
 1310 within%=fileOffset%-mapFileOffset%(i%)
 1320 part%=mapLength%(i%)-within%:IF part%>needed% THEN part%=needed%
 1330 bankOffset%=mapBankOffset%(i%)+within%
 1340 PROCtransfer(0,mapBank%(i%),bankOffset%,part%,destination%+destOffset%):fileOffset%=fileOffset%+part%:destOffset%=destOffset%+part%:needed%=needed%-part%
 1350 NEXT
 1360 IF needed%<>0 THEN ERROR 255,"DDB read exceeds mapped extents"
 1370 ENDPROC
 1380 DEF PROCinspectDDB
 1390 PROCreadfile(0,0,32,ddbHeader%)
 1400 version%=ddbHeader%?0:machineAndLanguage%=ddbHeader%?1
 1405 IF version%<1 OR version%>3 THEN ERROR 255,"Unsupported DDB version"
 1410 machine%=machineAndLanguage% DIV 16:language%=machineAndLanguage% AND 15
 1420 base%=FNbase(machine%)
 1430 IF base%<0 THEN ERROR 255,"Unknown DDB machine ID"
 1440 bigEndian%=0:IF machine%=5 OR machine%=6 THEN bigEndian%=-1
 1445 IF version%=1 THEN endOffset%=30:lastPointer%=28:headerSize%=32
 1450 IF version%>1 THEN PROCreadfile(0,0,60,ddbHeader%)
 1455 IF version%>1 THEN endOffset%=32:lastPointer%=30:headerSize%=60
 1460 endAddress%=FNword(endOffset%)
 1470 IF endAddress%-base%<>ddbSize% THEN ERROR 255,"DDB header size does not match file"
 1480 FOR pointerOffset%=8 TO lastPointer% STEP 2
 1490 pointer%=FNword(pointerOffset%)
 1500 IF pointer%<>0 AND (pointer%<base% OR pointer%>endAddress%) THEN ERROR 255,"DDB pointer outside file"
 1510 NEXT
 1520 PRINT "DDB header valid: v";version%;" machine ";machine%;" lang ";language%
 1530 PRINT "Counts: objects ";ddbHeader%?3;" locations ";ddbHeader%?4
 1540 PRINT "Messages ";ddbHeader%?5;" system ";ddbHeader%?6;" processes ";ddbHeader%?7
 1550 PRINT "Header end/base size: &";~endAddress%;" / ";ddbSize%;" bytes"
 1560 PRINT "Process table file offset: ";FNword(10)-base%
  1570 PROCinspectLocation:PROCinspectObject:PROCinspectMessages:ENDPROC
 1580 DEF FNbase(machine%)
 1590 IF machine%=0 OR machine%=5 OR machine%=6 OR machine%=13 OR machine%=15 THEN =0
 1600 IF machine%=1 THEN =&8400
 1610 IF machine%=2 THEN =&3880
 1620 IF machine%=3 THEN =&2880
 1630 IF machine%=4 OR machine%=7 THEN =&0100
 1640 IF machine%=14 THEN =&7080
 1650 =-1
 1660 DEF FNword(offset%)
 1670 IF bigEndian% THEN =?(ddbHeader%+offset%)*256+?(ddbHeader%+offset%+1)
 1680 =?(ddbHeader%+offset%)+256*?(ddbHeader%+offset%+1)
 1690 DEF PROCinspectLocation
  1700 LOCAL locationIndex%,locationCount%,locationLookup%,connectionLookup%
 1705 LOCAL locationTextOffset%,locationAddress%,textLength%,textPosition%,stored%
 1707 LOCAL character%,textEnded%,connectionAddress%,connectionOffset%,connectionLength%,connectionPosition%,direction%
 1708 LOCAL destination%,connectionEnded%,tokenIndex%
  1710 locationCount%=ddbHeader%?4
 1720 IF locationCount%=0 THEN PRINT "DDB has no locations.":ENDPROC
  1730 locationLookup%=FNword(14):connectionLookup%=FNword(20)
 1740 INPUT "Location index (255 skips)";locationIndex%
 1750 IF locationIndex%=255 THEN ENDPROC
 1760 IF locationIndex%<0 OR locationIndex%>=locationCount% THEN ERROR 255,"Location index outside DDB"
  1770 PROCprepareTokens
 1830 IF locationLookup%=0 OR connectionLookup%=0 THEN ERROR 255,"DDB location tables are missing"
 1840 PROCreadfile(0,locationLookup%-base%+2*locationIndex%,2,ddbHeader%)
 1850 locationAddress%=FNword(0):locationTextOffset%=locationAddress%-base%
 1860 IF locationTextOffset%<headerSize% OR locationTextOffset%>=ddbSize% THEN ERROR 255,"Location text pointer outside DDB"
 1870 textLength%=ddbSize%-locationTextOffset%:IF textLength%>1024 THEN textLength%=1024
 1880 PROCreadfile(0,locationTextOffset%,textLength%,locationData%)
 1890 PRINT "Location ";locationIndex%;" text: ";
 1900 textPosition%=0:textEnded%=0
 1910 REPEAT
 1920 IF textPosition%>=textLength% THEN ERROR 255,"Location text has no terminator"
 1930 stored%=locationData%?textPosition%:textPosition%=textPosition%+1
 1940 IF stored%=&F5 THEN textEnded%=-1:GOTO 1970
 1950 character%=stored% EOR &FF
 1960 IF tokenLength%>0 AND character%>=127 THEN tokenIndex%=character%-127:PROCprinttoken(tokenIndex%) ELSE PROCshowchar(character%)
 1970 UNTIL textEnded%
 1980 PRINT
 1990 PROCreadfile(0,connectionLookup%-base%+2*locationIndex%,2,ddbHeader%)
 2000 connectionAddress%=FNword(0):connectionOffset%=connectionAddress%-base%
 2010 IF connectionOffset%<headerSize% OR connectionOffset%>=ddbSize% THEN ERROR 255,"Connection pointer outside DDB"
 2020 connectionLength%=ddbSize%-connectionOffset%:IF connectionLength%>512 THEN connectionLength%=512
 2030 PROCreadfile(0,connectionOffset%,connectionLength%,connectionData%)
 2040 PRINT "Exits (direction,destination): ";
 2050 connectionPosition%=0:connectionEnded%=0
 2060 REPEAT
 2070 IF connectionPosition%>=connectionLength% THEN ERROR 255,"Connection list has no terminator"
 2080 direction%=connectionData%?connectionPosition%:connectionPosition%=connectionPosition%+1
 2090 IF direction%=&FF THEN connectionEnded%=-1:GOTO 2130
 2100 IF connectionPosition%>=connectionLength% THEN ERROR 255,"Truncated connection pair"
 2110 destination%=connectionData%?connectionPosition%:connectionPosition%=connectionPosition%+1
 2120 IF destination%>=locationCount% THEN ERROR 255,"Connection destination outside DDB"
 2125 PRINT direction%;",";destination%;" ";
 2130 UNTIL connectionEnded%
 2140 PRINT
 2150 ENDPROC
 2160 DEF PROCprinttoken(tokenIndex%)
 2170 LOCAL tokenPosition%,tokenNumber%,tokenByte%,tokenEnded%
 2180 tokenPosition%=0:tokenNumber%=0
 2185 IF tokenIndex%=0 THEN GOTO 2240
 2190 REPEAT
  2200 IF tokenPosition%>=tokenLength% THEN ERROR 255,"Text refers to missing token"
 2210 tokenByte%=tokenData%?tokenPosition%:tokenPosition%=tokenPosition%+1
 2220 IF tokenByte%>=128 THEN tokenNumber%=tokenNumber%+1
 2230 UNTIL tokenNumber%>=tokenIndex%
 2240 tokenEnded%=0
 2250 REPEAT
  2260 IF tokenPosition%>=tokenLength% THEN ERROR 255,"Text refers to missing token"
 2270 tokenByte%=tokenData%?tokenPosition%:tokenPosition%=tokenPosition%+1
 2280 PROCshowchar(tokenByte% AND 127)
 2290 IF tokenByte%>=128 THEN tokenEnded%=-1
 2300 UNTIL tokenEnded%
 2310 ENDPROC
 2320 DEF PROCshowchar(character%)
 2330 IF character%<32 OR character%>=127 THEN PRINT "?"; ELSE PRINT CHR$(character%);
 2340 ENDPROC
 2350 DEF PROCinspectObject
 2360 LOCAL objectIndex%,objectCount%,locationCount%,namesPointer%,initialPointer%,vocabularyPointer%,nounValue%,adjectiveValue%,initialValue%
 2365 LOCAL nounOffset%,adjectiveOffset%,initialOffset%
 2370 IF version%>1 THEN PROCreadfile(0,0,60,ddbHeader%) ELSE PROCreadfile(0,0,32,ddbHeader%)
 2380 objectCount%=ddbHeader%?3:locationCount%=ddbHeader%?4
 2390 IF objectCount%=0 THEN PRINT "DDB has no objects.":ENDPROC
 2400 namesPointer%=FNword(26):initialPointer%=FNword(24):vocabularyPointer%=FNword(22)
 2410 IF namesPointer%=0 OR initialPointer%=0 OR vocabularyPointer%=0 THEN ERROR 255,"DDB object tables are missing"
 2420 INPUT "Object index (255 skips)";objectIndex%
 2430 IF objectIndex%=255 THEN ENDPROC
 2440 IF objectIndex%<0 OR objectIndex%>=objectCount% THEN ERROR 255,"Object index outside DDB"
 2450 nounOffset%=namesPointer%-base%+2*objectIndex%
 2460 PROCreadfile(0,nounOffset%,2,ddbHeader%)
 2470 nounValue%=ddbHeader%?0:adjectiveValue%=ddbHeader%?1
 2480 initialOffset%=initialPointer%-base%+objectIndex%
 2490 PROCreadfile(0,initialOffset%,1,ddbHeader%)
 2500 initialValue%=ddbHeader%?0
 2510 IF initialValue%=255 THEN ERROR 255,"Object initial-position table is corrupt"
 2520 IF initialValue%<252 AND initialValue%>=locationCount% THEN ERROR 255,"Object starts at undefined location"
 2530 PRINT "Object ";objectIndex%;" name: ";
  2540 IF nounValue%=0 OR nounValue%=255 THEN PRINT "(no noun)"; ELSE PROCprintvocabularyword(nounValue%,vocabularyPointer%-base%,2)
  2550 IF adjectiveValue%<>0 AND adjectiveValue%<>255 THEN PRINT " ";:PROCprintvocabularyword(adjectiveValue%,vocabularyPointer%-base%,3)
 2560 PRINT
 2570 IF initialValue%=252 THEN PRINT "Starts: not created"
 2580 IF initialValue%=253 THEN PRINT "Starts: worn"
 2590 IF initialValue%=254 THEN PRINT "Starts: carried"
 2600 IF initialValue%<252 THEN PRINT "Starts in location ";initialValue%
 2610 ENDPROC
  2620 DEF PROCprintvocabularyword(wordValue%,vocabularyOffset%,expectedType%)
 2630 LOCAL recordIndex%,characterIndex%,found%,wordByte%
 2640 recordIndex%=0:found%=0
 2650 REPEAT
 2660 IF vocabularyOffset%+recordIndex%*7>=ddbSize% THEN ERROR 255,"Vocabulary scan exceeds DDB"
 2670 PROCreadfile(0,vocabularyOffset%+recordIndex%*7,7,ddbHeader%)
 2680 IF ddbHeader%?0=0 THEN ERROR 255,"Object vocabulary value not found"
  2690 IF ddbHeader%?5=wordValue% AND ddbHeader%?6=expectedType% THEN found%=-1 ELSE recordIndex%=recordIndex%+1:GOTO 2730
 2700 FOR characterIndex%=0 TO 4
 2710 wordByte%=(ddbHeader%?characterIndex%) EOR &FF:PROCshowchar(wordByte%)
 2720 NEXT
 2730 UNTIL found%
 2740 ENDPROC
 2750 DEF PROCprepareTokens
 2760 LOCAL compressionAddress%,systemLookup%,systemCount%,systemTextOffset%,tokenStart%
 2770 IF version%>1 THEN PROCreadfile(0,0,60,ddbHeader%) ELSE PROCreadfile(0,0,32,ddbHeader%)
 2780 compressionAddress%=FNword(8):systemLookup%=FNword(18):systemCount%=ddbHeader%?6
 2790 tokenLength%=0
 2800 IF compressionAddress%=0 THEN ENDPROC
 2810 IF systemCount%=0 OR systemLookup%=0 THEN ERROR 255,"Cannot bound DDB token table"
 2820 PROCreadfile(0,systemLookup%-base%,2,ddbHeader%)
 2830 systemTextOffset%=FNword(0)-base%:tokenStart%=compressionAddress%-base%:tokenLength%=systemTextOffset%-tokenStart%
 2840 IF tokenLength%<0 OR tokenLength%>1024 THEN ERROR 255,"DDB token table size is invalid"
 2850 IF tokenLength%>0 THEN PROCreadfile(0,tokenStart%,tokenLength%,tokenData%)
 2860 ENDPROC
 2870 DEF PROCinspectMessages
 2880 LOCAL messageCount%,systemCount%,messageLookup%,systemLookup%
 2890 IF version%>1 THEN PROCreadfile(0,0,60,ddbHeader%) ELSE PROCreadfile(0,0,32,ddbHeader%)
 2900 messageCount%=ddbHeader%?5:systemCount%=ddbHeader%?6
 2910 messageLookup%=FNword(16):systemLookup%=FNword(18)
 2920 IF messageCount%>0 AND messageLookup%=0 THEN ERROR 255,"DDB message table is missing"
 2930 IF systemCount%>0 AND systemLookup%=0 THEN ERROR 255,"DDB system-message table is missing"
 2940 PROCprepareTokens
  2950 IF messageCount%>0 THEN PROCinspectMessageTable(messageLookup%,messageCount%)
  2960 IF systemCount%>0 THEN PROCinspectMessageTable(systemLookup%,systemCount%)
 2970 ENDPROC
  2980 DEF PROCinspectMessageTable(lookupAddress%,itemCount%)
 2990 LOCAL itemIndex%,textAddress%,textOffset%,textLength%,textPosition%,stored%,character%,textEnded%
 3000 INPUT "Text index (255 skips)";itemIndex%
 3010 IF itemIndex%=255 THEN ENDPROC
 3020 IF itemIndex%<0 OR itemIndex%>=itemCount% THEN ERROR 255,"Text index outside DDB table"
 3030 PROCreadfile(0,lookupAddress%-base%+2*itemIndex%,2,ddbHeader%)
 3040 textAddress%=FNword(0):textOffset%=textAddress%-base%
 3050 IF textOffset%<headerSize% OR textOffset%>=ddbSize% THEN ERROR 255,"Text pointer outside DDB"
 3060 textLength%=ddbSize%-textOffset%:IF textLength%>1024 THEN textLength%=1024
 3070 PROCreadfile(0,textOffset%,textLength%,locationData%)
  3080 PRINT "Text ";itemIndex%;" text: ";
 3090 textPosition%=0:textEnded%=0
 3100 REPEAT
 3110 IF textPosition%>=textLength% THEN ERROR 255,"Text record has no terminator"
 3120 stored%=locationData%?textPosition%:textPosition%=textPosition%+1
 3130 IF stored%=&F5 THEN textEnded%=-1:GOTO 3160
 3140 character%=stored% EOR &FF
 3150 IF tokenLength%>0 AND character%>=127 THEN tokenIndex%=character%-127:PROCprinttoken(tokenIndex%) ELSE PROCshowchar(character%)
 3160 UNTIL textEnded%
 3170 PRINT
 3180 ENDPROC
  3600 DEF PROCbuildNativeMap
  3610 LOCAL i%,record%,nativeCount%,fileOffset%
  3620 nativeCount%=0
  3630 FOR i%=0 TO mapCount%-1
  3650 record%=3+7*nativeCount%
  3655 fileOffset%=mapFileOffset%(i%)
  3656 IF mapKind%(i%)=1 THEN fileOffset%=fileOffset%+ddbSize%
  3660 nativeMap%?record%=fileOffset% MOD 256
  3670 nativeMap%?(record%+1)=fileOffset% DIV 256
  3680 nativeMap%?(record%+2)=mapBank%(i%)
  3690 nativeMap%?(record%+3)=mapBankOffset%(i%) MOD 256
  3700 nativeMap%?(record%+4)=mapBankOffset%(i%) DIV 256
  3710 nativeMap%?(record%+5)=mapLength%(i%) MOD 256
  3720 nativeMap%?(record%+6)=mapLength%(i%) DIV 256
  3730 nativeCount%=nativeCount%+1
  3750 NEXT
  3760 IF nativeCount%=0 OR nativeCount%>8 THEN ERROR 255,"Native asset extent map is invalid"
  3770 nativeMap%?0=nativeCount%
  3780 nativeMap%?1=ddbSize% MOD 256
  3790 nativeMap%?2=ddbSize% DIV 256
  3792 record%=3+7*nativeCount%
  3793 IF graphicsSize%>0 THEN nativeMap%?record%=graphicsSize% MOD 256:nativeMap%?(record%+1)=graphicsSize% DIV 256
  3796 IF nativeMap%<&1AD6 OR nativeMap%+60>=HIMEM THEN ERROR 255,"Native map overlaps interpreter or font memory"
  3800 PRINT "Native DDB and graphics extents: ";nativeCount%;"  map address: &";~nativeMap%
  3810 ENDPROC
