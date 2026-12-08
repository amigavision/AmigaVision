; Called in place of OpenScreenTagList. Only DBLPAL HIRESFF is repositioned.
center_screen:
 cmp.l #$000a9004,28(a1) ; SA_DisplayID from the native tag list
 beq center_dblpal
 jmp -612(a6)
center_dblpal:
 movem.l d1-d7/a0-a6,-(sp)
 move.l a0,d7 ; original NewScreen pointer
 move.l a1,a2 ; original tags
 lea -56(sp),sp ; six TagItems followed by a Rectangle
 move.l sp,a3
 move.l #$000a9004,a0
 lea 48(a3),a1
 moveq #2,d0 ; OSCAN_STANDARD: respect the mode's configured viewport
 jsr -474(a6) ; intuition.library/QueryOverscan
 tst.l d0
 beq center_original
 ; Center the unchanged bitmap inside the queried display rectangle.
 move.w 52(a3),d0 ; MaxX
 ext.l d0
 move.w 48(a3),d1 ; MinX
 ext.l d1
 add.l d1,d0
 addq.l #1,d0
 sub.l 4(a2),d0 ; image width
 asr.l #1,d0
 move.l #$80000021,(a3) ; SA_Left
 move.l d0,4(a3)
 move.w d0,48(a3)
 add.l 4(a2),d0
 subq.l #1,d0
 move.w d0,52(a3)
 move.w 54(a3),d0 ; MaxY
 ext.l d0
 move.w 50(a3),d1 ; MinY
 ext.l d1
 add.l d1,d0
 addq.l #1,d0
 sub.l 12(a2),d0 ; image height
 asr.l #1,d0
 addq.l #4,d0 ; DBLPAL: balance outer panel and Now Playing descenders
 move.l #$80000022,8(a3) ; SA_Top
 move.l d0,12(a3)
 move.w d0,50(a3)
 add.l 12(a2),d0
 subq.l #1,d0
 move.w d0,54(a3)
 move.l #$80000033,16(a3) ; SA_DClip, centered image-sized clip
 lea 48(a3),a0
 move.l a0,20(a3)
 move.l #$80000039,24(a3) ; SA_AutoScroll = FALSE
 clr.l 28(a3)
 move.l #$8000003f,32(a3) ; SA_Exclusive: blank margins, no Workbench behind
 move.l #1,36(a3)
 move.l #2,40(a3) ; TAG_MORE: retain every native screen option
 move.l a2,44(a3)
 move.l a3,a1
 bra center_open
center_original:
 move.l a2,a1
center_open:
 move.l d7,a0
 jsr -612(a6)
 lea 56(sp),sp
 movem.l (sp)+,d1-d7/a0-a6
 rts
