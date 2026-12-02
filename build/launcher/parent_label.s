; Called by the native parent-row constructor. Native code owns/copies the name.
 org PATCH_BASE
label:
 movem.l d0-d7/a0-a6,-(sp)
 lea buffer(pc),a0
 lea home(pc),a1
copy_home:
 move.b (a1)+,(a0)+
 bne copy_home
 move.l d6,a0 ; navigator
 move.l 8(a0),a1 ; current directory, with optional trailing slash
 move.l a1,d0
 beq finished
 move.l 4(a0),a2 ; configuration root path
 move.l a2,d0
 beq finished
 move.l 4(a2),a2
 move.l a2,d0
 beq finished
 ; Count configured root prefix. Don't infer Home from physical path depth.
 moveq #0,d1
root_length:
 tst.b (a2,d1.l)
 beq root_ready
 addq.l #1,d1
 cmp.l #512,d1
 blo root_length
 bra finished
root_ready:
 moveq #0,d2
path_length:
 tst.b (a1,d2.l)
 beq path_ready
 addq.l #1,d2
 cmp.l #512,d2
 blo path_length
 bra finished
path_ready:
 cmp.l d1,d2
 bls finished
trim_current:
 cmp.b #'/',-1(a1,d2.l)
 bne find_parent
 subq.l #1,d2
 cmp.l d1,d2
 bls finished
 bra trim_current
find_parent:
 subq.l #1,d2
 cmp.l d1,d2
 blo finished
 cmp.b #'/',(a1,d2.l)
 bne find_parent
 ; d2 is the slash before the current directory: parent name ends here.
 move.l d2,d3
trim_parent:
 cmp.l d1,d3
 bls finished
 cmp.b #'/',-1(a1,d3.l)
 bne parent_start
 subq.l #1,d3
 bra trim_parent
parent_start:
 move.l d3,d4
scan_parent:
 cmp.l d1,d4
 bls parent_found
 cmp.b #'/',-1(a1,d4.l)
 beq parent_found
 subq.l #1,d4
 bra scan_parent
parent_found:
 move.l d3,d5
 sub.l d4,d5
 beq finished
 cmp.l #4,d5
 blo suffix_done
 cmp.b #'.',-4(a1,d3.l)
 bne suffix_done
 move.b -3(a1,d3.l),d0
 or.b #$20,d0
 cmp.b #'a',d0
 bne suffix_done
 move.b -2(a1,d3.l),d0
 or.b #$20,d0
 cmp.b #'v',d0
 bne suffix_done
 move.b -1(a1,d3.l),d0
 or.b #$20,d0
 cmp.b #'s',d0
 bne suffix_done
 subq.l #4,d5
suffix_done:
 tst.l d5
 beq finished
 lea buffer(pc),a0
 lea prefix(pc),a2
copy_prefix:
 move.b (a2)+,d0
 beq copy_name
 move.b d0,(a0)+
 bra copy_prefix
copy_name:
 adda.l d4,a1
 move.l d5,d7
 cmp.l #20,d5 ; standard 30-character navigation width minus 10-char prefix
 bls length_ready
 moveq #17,d5 ; reserve three characters for ellipsis
length_ready:
 subq.l #1,d5
copy_parent:
 move.b (a1)+,(a0)+
 dbra d5,copy_parent
 cmp.l #20,d7
 bls terminate
 move.b #'.',(a0)+
 move.b #'.',(a0)+
 move.b #'.',(a0)+
terminate:
 clr.b (a0)
finished:
 lea buffer(pc),a0
 move.l a0,32(sp) ; output A0; all other registers restored
 movem.l (sp)+,d0-d7/a0-a6
 rts
home: dc.b '< Home',0
prefix: dc.b '< Back to ',0
 cnop 0,2
buffer: dcb.b 32,0
 cnop 0,4
 dc.b 'AVSPAR02'
 dc.l PATCH_BASE
