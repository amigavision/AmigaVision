; Search page: query first, scan a compact index only after three characters.
 org PATCH_BASE
 dc.l actions-PATCH_BASE,parse-PATCH_BASE,paths-PATCH_BASE,keys-PATCH_BASE
 dc.l leave-PATCH_BASE,cleanup-PATCH_BASE,state-PATCH_BASE,query-PATCH_BASE
 dc.l refresh-PATCH_BASE,matches-PATCH_BASE,launch_path-PATCH_BASE,cursor_text-PATCH_BASE
 dc.l update_query-PATCH_BASE,query_selectable-PATCH_BASE,load_image_guard-PATCH_BASE,load_text_guard-PATCH_BASE
 dc.l render_step-PATCH_BASE,render_item-PATCH_BASE,clear_preview-PATCH_BASE
 dc.l sync_cursor-PATCH_BASE,serialize_search-PATCH_BASE,reload_guard-PATCH_BASE
 dc.l zoom_actions-PATCH_BASE,zoom_read-PATCH_BASE,zoom_geometry-PATCH_BASE,zoom_draw-PATCH_BASE
 dc.l zoom_state-PATCH_BASE,zoom_plane-PATCH_BASE,zoom_file-PATCH_BASE,zoom_path-PATCH_BASE
 dc.l clear_menu_mask-PATCH_BASE,center_screen-PATCH_BASE

actions:
 movem.l d0-d7/a0-a6,-(sp)
 lea state(pc),a3
 move.l d4,4(a3)
 bsr zoom_actions
 lea state(pc),a3
 cmp.l #3,d0
 beq zoom_resumed
 cmp.l #2,d0
 beq action_done
 tst.l d0
 bne consume
 tst.l 48(a3)
 beq normal_action
 cmp.l #$45,8(a3)
 beq consume
 clr.l 48(a3)
normal_action:
 tst.l (a3)
 bne editing
 cmp.l #9,d6
 bne key_released
 move.l d4,a0
 cmp.l #'/',46(a0)
 bne key_released
 cmp.l #'/',12(a3)
 beq consume
 move.l #'/',12(a3)
 bsr open_search
 bra consume
editing:
 cmp.l #1,d6
 beq cursor_checked
 cmp.l #8,d6
 bhs cursor_checked
 bsr sync_cursor
cursor_checked:
 tst.l d6
 bne edit_event
 tst.l 52(a3)
 beq continue_scan
 clr.l 52(a3)
 cmp.l #3,16(a3)
 blo edit_event
 bsr refresh
continue_scan:
 tst.l 64(a3)
 beq edit_event
 cmp.l #3,64(a3)
 bne scan_pending
 bsr render_step
 bra scan_returned
scan_pending:
 bsr scan_step
scan_returned:
 lea state(pc),a3
 move.l 4(a3),d4
 move.l 24(sp),d6
edit_event:
 move.l d4,a0
 cmp.w #2,36(a0)
 bhs check_results
 move.l #-1000,-32(a5) ; no artwork work while editing
check_results:
 tst.l 20(a3)
 bne check_escape
 move.l #-1000,-32(a5) ; no result: don't load Favorites' empty metadata
check_escape:
 cmp.l #5,d6
 beq exit_search
 cmp.l #8,d6
 bne check_space
 cmp.l #$41,8(a3)
 bne exit_search
 cmp.l #$10041,12(a3)
 beq consume
 move.l #$10041,12(a3)
 tst.l 16(a3)
 beq consume
 subq.l #1,16(a3)
 lea query(pc),a0
 move.l 16(a3),d0
 clr.b (a0,d0.l)
 bsr query_changed
 bra consume
check_space:
 cmp.l #10,d6
 bne check_character
 cmp.l #$40,8(a3)
 bne action_done
 moveq #32,d0
 bra append_character
check_character:
 cmp.l #9,d6
 bne check_select
 move.l d4,a0
 move.l 46(a0),d0
append_character:
 cmp.l #32,d0
 blo consume
 cmp.l 12(a3),d0
 beq consume
 move.l d0,12(a3)
 move.l 16(a3),d1
 cmp.l #48,d1
 bhs consume
 lea query(pc),a0
 move.b d0,(a0,d1.l)
 addq.l #1,d1
 clr.b (a0,d1.l)
 move.l d1,16(a3)
 bsr query_changed
 bra consume
check_select:
 clr.l 12(a3)
 cmp.l #1,d6
 blo navigation_ready
 cmp.l #4,d6
 bhi navigation_ready
 tst.l 52(a3)
 bne consume
 tst.l 64(a3)
 bne consume
 tst.l 20(a3)
 beq consume
navigation_ready:
 cmp.l #1,d6
 bne select_or_edit
 move.l d4,a0
 cmp.w #2,36(a0)
 bne select_or_edit
 bsr cancel_image
 bsr clear_preview
 bsr redraw_query
 bra consume
select_or_edit:
 cmp.l #6,d6
 beq no_empty_select
 cmp.l #7,d6
 bne action_done
 bra no_empty_select
no_empty_select:
 tst.l 64(a3)
 bne consume
 tst.l 52(a3)
 bne consume
 tst.l 20(a3)
 beq consume
 move.l d4,a0
 move.w 36(a0),d0
 add.w 42(a0),d0
 cmp.w #2,d0
 blo consume
 bra action_done
exit_search:
 bsr cancel_image
 clr.l (a3) ; root redraw must use ordinary separator normalization
 move.l 4(a3),a0
 move.l 8(a0),a0
 clr.l 12(a0)
 move.l 4(a0),a1
 move.l 4(a1),-(sp) ; configured launcher root
 move.l (a0),a1
 move.l 32(a1),a1
 jsr (a1)
 addq.l #4,sp
 pea 0.w
 pea 0.w
 pea 0.w
 move.l d4,a0
 move.l (a0),a1
 move.l 40(a1),a1
 jsr (a1)
 lea 12(sp),sp
 bsr release_buffers
 lea state(pc),a3
 move.l #1,48(a3)
 bra consume
key_released:
 clr.l 12(a3)
 bra action_done
zoom_resumed:
 clr.l 24(sp)
 clr.l 8(sp)
 move.l #14,-32(a5) ; immediate thumbnail already requested; skip native load_text
 bra action_done
consume:
 clr.l 24(sp)
 clr.l 8(sp)
 clr.l -32(a5)
action_done:
 movem.l (sp)+,d0-d7/a0-a6
 ifd NATIVE_ACTION
 move.l d2,d5
 move.l d6,d0
 endif
 bra.w OLD_ACTION

keys:
 move.l a0,-(sp)
 move.l d1,-(sp)
 lea state(pc),a0
 move.l d0,d1
 and.l #$ffff,d1
 move.l d1,8(a0)
 lea zoom_state(pc),a0
 move.l d5,64(a0) ; ReadJoyPort snapshot before native action dispatch
 move.l (sp)+,d1
 move.l (sp)+,a0
 bra.w OLD_KEYS

open_search:
 bsr cancel_image
 bsr clear_preview
 clr.l 76(a3)
 clr.l 88(a3)
 clr.l 96(a3)
 clr.l 64(a3)
 lea index_path(pc),a0
 move.l a0,-(sp)
 bsr.w $9fce
 addq.l #4,sp
 lea state(pc),a3
 tst.l d0
 ble open_done
 cmp.l #2097152,d0
 bhi open_done
 addq.l #1,d0
 move.l d0,28(a3)
 moveq #1,d1
 move.l -40(a4),a6
 jsr -198(a6)
 move.l d0,24(a3)
 beq open_failed
 move.l #65536,d0
 moveq #1,d1
 jsr -198(a6)
 move.l d0,36(a3)
 beq open_failed
 lea index_path(pc),a0
 move.l a0,d1
 move.l #1005,d2
 move.l -44(a4),a6
 jsr -30(a6)
 move.l d0,d7
 beq open_failed
 move.l d7,d1
 move.l 24(a3),d2
 move.l 28(a3),d3
 subq.l #1,d3
 jsr -42(a6)
 move.l d0,d6
 move.l d7,d1
 jsr -36(a6)
 cmp.l #0,d6
 ble open_failed
 move.l 28(a3),d0
 subq.l #1,d0
 cmp.l d0,d6
 bne open_failed
 move.l 24(a3),a0
 clr.b (a0,d6.l)
 lea ram_directory(pc),a0
 move.l a0,d1
 jsr -120(a6)
 tst.l d0
 beq directory_ready
 move.l d0,d1
 jsr -90(a6)
directory_ready:
 move.l #1,(a3)
 clr.l 16(a3)
 clr.l 52(a3)
 lea query(pc),a0
 clr.b (a0)
 bsr refresh
 tst.l d0
 beq open_failed
open_done:
 rts
open_failed:
 bsr release_buffers
 rts

cancel_image:
 lea state(pc),a3
 move.l 4(a3),a0
 move.l 12(a0),a0
 move.l a0,d0
 beq cancel_done
 move.l a0,-(sp)
 pea 7.w
 pea 0.w
 move.l (a0),a1
 move.l 12(a1),a1
 jsr (a1)
 lea 12(sp),sp
cancel_done:
 lea state(pc),a3
 rts

query_changed:
 move.l 4(a3),a0
 cmp.w #0,36(a0)
 beq already_editing
 bsr cancel_image
 bsr clear_preview
already_editing:
 cmp.l #3,64(a3)
 bne publication_intact
 clr.l 88(a3) ; a cancelled partial render is not a cached complete list
publication_intact:
 clr.l 64(a3) ; cancel any old query's partial scan immediately
 clr.l 52(a3)
 cmp.l #3,16(a3)
 blo short_query
 move.l #1,52(a3) ; ready on the next input check, no debounce delay
 bra update_query
short_query:
 bsr update_query
 bsr clear_results
 rts

update_query:
 ; Update the owned query item and its one-bit mask row in place. No cache
 ; writes, directory reloads, bitmap allocations, or result rendering here.
 move.l 4(a3),a2
 move.l 8(a2),a0
 move.l 20(a0),a0
 move.l (a0),a0
 move.l a0,d5
 move.l 36(a3),a2
 move.l a2,d6
 lea prompt(pc),a0
 bsr append_text
 lea query(pc),a0
 move.l 16(a3),d0
 cmp.l #22,d0
 bls query_tail
 sub.l #22,d0
 adda.l d0,a0
query_tail:
 bsr append_text
 clr.b (a2)
 move.l a2,d7
 sub.l d6,d7
 move.l d5,a0
 move.l (a0),-(sp)
 move.l d6,-(sp)
 move.l d7,-(sp)
 bsr.w $9c10
 lea 12(sp),sp
 lea state(pc),a3
 move.l d5,a0
 move.l d7,4(a0)
 move.l #4,8(a0) ; query is informational, never reverse-highlighted

redraw_query:
 ; Restore the former result selection once, plus the edited row only.
 move.l 4(a3),a0
 moveq #0,d0
 move.w 36(a0),d0
 move.w #0,36(a0)
 clr.w 42(a0)
 move.l d0,d7
 move.l 8(a0),a0
 move.l 20(a0),a0
 move.l (a0),d5
 moveq #0,d6
 bsr render_item
 lea state(pc),a3
 ; Spacer text and pixels must stay blank after cached-window transitions.
 move.l 4(a3),a0
 move.l 8(a0),a0
 move.l 20(a0),a0
 move.l 4(a0),d5
 move.l d5,a0
 clr.l 4(a0)
 move.l #4,8(a0)
 move.l (a0),a1
 move.l a1,d0
 beq spacer_cleared_again
 clr.b (a1)
 clr.w -2(a1)
spacer_cleared_again:
 moveq #1,d6
 bsr render_item
 lea state(pc),a3
 move.l #1,92(a3)
 move.l d7,d0
 cmp.w #0,d0
 bls redraw_input
 move.l 4(a3),a0
 move.l d0,-(sp)
 move.l d0,-(sp)
 move.l (a0),a1
 move.l 28(a1),a1
 jsr (a1)
 addq.l #8,sp
 lea state(pc),a3
redraw_input:
 pea 0.w
 pea 1.w
 move.l 4(a3),a0
 move.l (a0),a1
 move.l 28(a1),a1
 jsr (a1)
 addq.l #8,sp
 lea state(pc),a3
 rts

refresh:
 move.l a5,-(sp)
 clr.l -(sp)
 clr.l 20(a3)
 move.l 36(a3),a2
 move.b #'0',(a2)+
 move.b #'0',(a2)+
 move.b #'0',(a2)+
 move.b #10,(a2)+
 move.b #'S',(a2)+
 lea prompt(pc),a0
 bsr append_text
 lea query(pc),a0
 move.l 16(a3),d0
 cmp.l #22,d0
 bls visible_query
 sub.l #22,d0
 adda.l d0,a0
visible_query:
 bsr append_text
 move.b #10,(a2)+
 move.b #'S',(a2)+
 move.b #' ',(a2)+ ; nonzero cache label length avoids reusing previous text
 move.b #10,(a2)+
 tst.l 52(a3)
 bne write_page
 cmp.l #3,16(a3)
 blo write_page
 move.l 24(a3),56(a3)
 move.l a2,60(a3)
 move.l #1,64(a3)
 move.l #1,(sp)
 bra refresh_done

scan_step:
 move.l a5,-(sp)
 clr.l -(sp)
 move.l 60(a3),a2
 cmp.l #2,64(a3)
 beq write_page
 move.l 56(a3),a5
 moveq #31,d4 ; at most 32 records, then yield to input
scan:
 ; A key arriving during a batch preempts matching before the next record.
 move.l -520(a4),a6
 jsr -48(a6)
 and.l #$ffff,d0
 cmp.l #$ff,d0
 bne yield_scan
 tst.b (a5)
 beq scan_done
 move.l a5,d5
 move.l a5,a0
 moveq #0,d7
find_title:
 move.b (a0)+,d0
 beq scan_done
 cmp.b #9,d0
 bne not_title
 tst.l d7
 bne not_title
 move.l a0,d7
not_title:
 cmp.b #10,d0
 bne find_title
 move.l a0,d6 ; next record
 tst.l d7
 beq next_record
 move.l d7,a0
 movem.l d5-d6/a2-a3,-(sp)
 bsr matches
 movem.l (sp)+,d5-d6/a2-a3
 tst.l d0
 beq next_record
 move.l d5,a0
 moveq #0,d1
copy_record:
 move.b (a0)+,d0
 cmp.b #9,d0
 bne copy_byte
 addq.l #1,d1
 cmp.l #2,d1
 beq copied_title
copy_byte:
 move.b d0,(a2)+
 cmp.l d6,a0
 bne copy_record
 bra copied_record
copied_title:
 move.b #10,(a2)+
copied_record:
 addq.l #1,20(a3)
 cmp.l #100,20(a3)
 bhs scan_done
next_record:
 move.l d6,a5
 dbra d4,scan
yield_scan:
 move.l a5,56(a3)
 move.l a2,60(a3)
 bra refresh_done
scan_done:
 move.l #2,64(a3)
 move.l a2,60(a3)
write_page:
 ; Check the current raw key before publishing: a newly arrived key wins.
 tst.l 64(a3)
 beq publish_page
 move.l -520(a4),a6
 jsr -48(a6)
 and.l #$ffff,d0
 cmp.l #$ff,d0
 bne refresh_done
publish_page:
 clr.l 64(a3)
 ; The query row is already painted. Identical results need no cache write,
 ; directory parse, bitmap allocation, or panel redraw.
 move.l 36(a3),a0
 moveq #2,d1
skip_headers:
 cmp.b #10,(a0)+
 bne skip_headers
 dbra d1,skip_headers
 moveq #0,d0
result_hash:
 cmpa.l a2,a0
 beq hash_complete
 moveq #0,d1
 move.b (a0)+,d1
 rol.l #5,d0
 eor.l d1,d0
 bra result_hash
hash_complete:
 move.l d0,68(a3)
 tst.l 88(a3)
 beq changed_results
 cmp.l 72(a3),d0
 bne changed_results
 move.l #1,(sp)
 bra refresh_done
changed_results:
 tst.l 76(a3)
 beq initialize_slots
 move.l 36(a3),a0
 moveq #2,d0
result_start:
 cmp.b #10,(a0)+
 bne result_start
 dbra d0,result_start
 move.l a0,80(a3)
 move.l #2,84(a3)
 move.l 20(a3),d0
 cmp.l 96(a3),d0
 bhs render_extent
 move.l 96(a3),d0
render_extent:
 move.l d0,96(a3)
 addq.l #2,d0
 move.l d0,100(a3)
 clr.l 88(a3)
 move.l #3,64(a3)
 move.l #1,(sp)
 bra refresh_done
initialize_slots:
 ; Q strings reserve enough owned storage for future source/title aliases.
 moveq #99,d4
empty_slots:
 lea empty_slot(pc),a0
 bsr append_text
 dbra d4,empty_slots
 move.l 36(a3),a0
 move.b #'1',(a0)
 move.b #'0',1(a0)
 move.b #'2',2(a0)
 move.l a2,d7
 sub.l a0,d7
 lea output_path(pc),a0
 move.l a0,d1
 move.l #1006,d2
 move.l -44(a4),a6
 jsr -30(a6)
 move.l d0,d6
 beq refresh_done
 move.l d6,d1
 move.l 36(a3),d2
 move.l d7,d3
 jsr -48(a6)
 move.l d0,d5
 move.l d6,d1
 jsr -36(a6)
 cmp.l d7,d5
 bne refresh_done
 move.l 4(a3),a0
 move.l 8(a0),a0
 move.l #1,12(a0)
 move.l 4(a0),a1
 move.w 58(a1),44(a3)
 move.w #1,58(a1)
 lea page_path(pc),a1
 move.l a1,-(sp)
 move.l (a0),a1
 move.l 32(a1),a1
 jsr (a1)
 addq.l #4,sp
 pea 0.w
 pea 0.w ; select the editable query row
 pea 0.w
 lea state(pc),a3
 move.l 4(a3),a0
 move.l (a0),a1
 move.l 40(a1),a1
 jsr (a1)
 lea 12(sp),sp
 lea state(pc),a3
 move.l 4(a3),a0
 move.l 8(a0),a0
 move.l 4(a0),a0
 move.w 44(a3),58(a0)
 ; Native cache names have capacity equal to their initial short label.
 ; The editable field must own a larger E string before any key is accepted.
 pea 64.w
 bsr.w $9cb2
 addq.l #4,sp
 move.l d0,d5
 beq field_allocation_failed
 lea state(pc),a3
 move.l 4(a3),a0
 move.l 8(a0),a0
 move.l 20(a0),a0
 move.l (a0),a0
 move.l a0,d6
 move.l d5,-(sp)
 move.l (a0),-(sp)
 pea -1.w
 bsr.w $9c10
 lea 12(sp),sp
 move.l d6,a0
 move.l (a0),-(sp)
 bsr.w $a114
 addq.l #4,sp
 move.l d6,a0
 move.l d5,(a0)
 lea state(pc),a3
 bra field_ready
field_allocation_failed:
 ; Do not leave an active editor with a too-small destination buffer.
 lea state(pc),a3
 clr.l (a3)
 bra refresh_done
field_ready:
 move.l 4(a3),a0
 move.l 8(a0),a0
 move.l 20(a0),a0
 move.l 4(a0),a1
 clr.l 4(a1)
 move.l #4,8(a1)
 move.l (a1),d0
 beq spacer_name_cleared
 move.l d0,a1
 clr.b (a1)
 clr.w -2(a1)
spacer_name_cleared:
 moveq #99,d0
 lea 8(a0),a0
blank_initial:
 move.l (a0)+,a1
 move.l #4,8(a1)
 dbra d0,blank_initial
 move.l 68(a3),72(a3)
 move.l #1,88(a3)
 move.l #1,76(a3)
 move.l #1,92(a3)
 bsr redraw_query
 move.l #1,(sp)
refresh_done:
 move.l (sp)+,d0
 move.l (sp)+,a5
 rts
append_text:
 move.b (a0)+,d0
 beq text_done
 move.b d0,(a2)+
 bra append_text
text_done:
 rts

; Literal substring match, stopping at the record's newline. No allocations.
matches:
 lea query(pc),a1
next_start:
 move.l a0,a2
 lea query(pc),a1
compare:
 moveq #0,d0
 move.b (a1)+,d0
 beq match_yes
 moveq #0,d1
 move.b (a2)+,d1
 beq match_no
 cmp.b #10,d1
 beq match_no
 cmp.b #'A',d0
 blo folded_query
 cmp.b #'Z',d0
 bhi folded_query
 add.b #32,d0
folded_query:
 cmp.b #'A',d1
 blo folded_title
 cmp.b #'Z',d1
 bhi folded_title
 add.b #32,d1
folded_title:
 cmp.b d0,d1
 bne mismatch
 bra compare
mismatch:
 addq.l #1,a0
 tst.b (a0)
 beq match_no
 cmp.b #10,(a0)
 bne next_start
match_no:
 moveq #0,d0
 rts
match_yes:
 moveq #1,d0
 rts

leave:
 movem.l d0-d7/a0-a6,-(sp)
 bsr release_buffers
 movem.l (sp)+,d0-d7/a0-a6
 bra.w OLD_LEAVE
cleanup:
 movem.l d0-d7/a0-a6,-(sp)
 bsr release_buffers
 movem.l (sp)+,d0-d7/a0-a6
 bra.w OLD_CLEANUP
release_buffers:
 bsr zoom_restore
 lea state(pc),a3
 move.l 24(a3),d0
 beq free_output
 move.l d0,a1
 move.l 28(a3),d0
 move.l -40(a4),a6
 jsr -210(a6)
 clr.l 24(a3)
free_output:
 move.l 36(a3),d0
 beq released
 move.l d0,a1
 move.l #65536,d0
 move.l -40(a4),a6
 jsr -210(a6)
 clr.l 36(a3)
released:
 clr.l 76(a3)
 clr.l 88(a3)
 clr.l 64(a3)
 clr.l 52(a3)
 clr.l (a3)
 rts
parse:
 movem.l d0-d7/a0-a6,-(sp)
 move.l -76(a5),a2
 cmp.b #'Q',(a2)
 bne parse_done
 addq.l #1,a2
 move.l a2,d4
 moveq #0,d6
 moveq #0,d7
parse_length:
 move.b (a2,d7.l),d0
 beq parse_allocate
 cmp.b #10,d0
 beq parse_allocate
 cmp.b #9,d0
 bne no_tab
 move.l d7,d6
no_tab:
 addq.l #1,d7
 cmp.l #508,d7
 blo parse_length
parse_allocate:
 tst.l d6
 beq parse_done
 move.l #511,-(sp)
 bsr.w $9cb2
 addq.l #4,sp
 move.l d0,d5
 beq parse_done
 move.l d5,-(sp)
 move.l d4,-(sp)
 move.l d7,-(sp)
 bsr.w $9c10
 lea 12(sp),sp
 move.l -24(a5),a0
 move.l 16(a0),d0
 subq.l #1,d0
 lsl.l #2,d0
 move.l 20(a0),a0
 move.l (a0,d0.l),a2
 move.l a2,d3
 move.l (a2),-(sp)
 bsr.w $a114
 addq.l #4,sp
 move.l d3,a2
 move.l d5,(a2)
 move.l #2,8(a2)
 move.l d5,a0
 clr.b (a0,d6.l)
 move.w d6,-2(a0)
 addq.l #1,d6
 sub.l d6,d7
 cmp.l #30,d7
 bls alias_length
 moveq #30,d7
alias_length:
 swap d6
 move.w d7,d6
 move.l d6,4(a2)
parse_done:
 movem.l (sp)+,d0-d7/a0-a6
 movem.l d0-d1/a0-a1,-(sp) ; replay original parser prologue
 move.l -76(a5),a0 ; replay the second overwritten instruction too
 bra.w OLD_PARSE+8

paths:
 movem.l d0-d7/a0-a6,-(sp)
 move.l a0,a2
 moveq #0,d0
 move.w 36(a2),d0
 moveq #0,d1
 move.w 42(a2),d1
 add.l d1,d0
 move.l 8(a2),a0
 move.l 20(a0),a0
 lsl.l #2,d0
 move.l (a0,d0.l),a0
 move.l 4(a0),d0
 swap d0
 and.l #$ffff,d0
 beq native_path
 move.l (a0),a2
 cmp.b #'A',(a2)
 bne native_path
 cmp.b #'V',1(a2)
 bne native_path
 cmp.b #'S',2(a2)
 bne native_path
 cmp.b #':',3(a2)
 bne native_path
 move.l 68(sp),a3 ; dst, native E stack arguments before LINK
 move.l 64(sp),d7 ; suffix
 move.l a3,-(sp)
 move.l a2,-(sp)
 pea -1.w
 bsr.w $9c10
 lea 12(sp),sp
 move.l 68(sp),-(sp)
 move.l 68(sp),-(sp)
 pea -1.w
 bsr.w $9c4a
 lea 12(sp),sp
 movem.l (sp)+,d0-d7/a0-a6
 moveq #0,d0
 rts
native_path:
 movem.l (sp)+,d0-d7/a0-a6
 link a5,#0
 movem.l d6-d7,-(sp)
 bra.w $6d5c

; Native launch construction used nav.path + item.name, bypassing get_item_path.
; Resolve through the same path getter used for artwork and metadata instead.
launch_path:
 move.l d3,-(sp)
 pea run_suffix(pc)
 move.l d4,a0
 move.l (a0),a1
 move.l 24(a1),a1
 jsr (a1)
 addq.l #8,sp
 bra.w $52d4
run_suffix: dc.b '.run',0
 even

; Cursor is a graphic, never a character in the query string.
cursor_text:
 movem.l d0-d7/a0-a6,-(sp)
 move.l d0,d1
 swap d1
 and.l #$ffff,d1
 adda.l d1,a0
 and.l #$ffff,d0
 moveq #0,d7
 lea state(pc),a2
 tst.l (a2)
 beq text_only
 move.l 4(a2),a2
 move.l 8(a2),a3
 move.l 20(a3),a3
 move.l 4(a3),a3
 cmpa.l (a3),a0
 beq cursor_done ; never render the spacer, including native window rebuilds
 cmp.w #0,36(a2)
 bne text_only
 move.l 8(a2),a2
 move.l 20(a2),a2
 move.l (a2),a2
 cmpa.l (a2),a0
 bne text_only
 moveq #1,d7
text_only:
 jsr -60(a6)
 tst.l d7
 beq cursor_done
 move.l 36(sp),a1
 moveq #0,d0
 move.w 36(a1),d0
 moveq #0,d1
 move.w 38(a1),d1
 move.l d0,d2
 add.w 60(a1),d2
 subq.w #2,d2
 move.l d1,d3
 sub.w 62(a1),d1
 addq.w #1,d3
 jsr -306(a6)
cursor_done:
 movem.l (sp)+,d0-d7/a0-a6
 rts

; Treat only the search field as a navigation target during normalization.
; It remains type 4, so the independent highlight guard never reverses it.
query_selectable:
 move.l a0,-(sp)
 lea state(pc),a0
 tst.l (a0)
 beq native_empty
 cmp.l #0,d0
 bne native_empty
 moveq #1,d1
 move.l (sp)+,a0
 tst.l d1 ; Z=0: selectable, without changing its informational type
 rts
native_empty:
 move.l (sp)+,a0
 move.l d0,d1
 lsl.l #2,d1
 move.l (a4,d1.l),a0
 cmp.l #4,8(a0)
 rts

; Defense at the actual load entry points, independent of screenshot timers.
loading_allowed:
 move.l a1,-(sp)
 lea zoom_state(pc),a1
 tst.l (a1)
 bne suppress_load
 lea state(pc),a1
 tst.l (a1)
 beq allow_load
 cmpa.l 4(a1),a0
 bne allow_load
 tst.l 52(a1)
 bne suppress_load
 tst.l 64(a1)
 bne suppress_load
 cmp.w #2,36(a0)
 blo suppress_load
allow_load:
 move.l (sp)+,a1
 moveq #1,d0
 rts
suppress_load:
 move.l (sp)+,a1
 moveq #0,d0
 rts
load_image_guard:
 move.l d0,-(sp)
 bsr loading_allowed
 tst.l d0
 beq image_suppressed
 move.l (sp)+,d0
 link a5,#0
 movem.l d6-d7,-(sp)
 bra.w $6de6
image_suppressed:
 move.l (sp)+,d0
 rts
load_text_guard:
 move.l d0,-(sp)
 bsr loading_allowed
 tst.l d0
 beq text_suppressed
 move.l (sp)+,d0
 link a5,#-36
 move.l a0,-16(a5)
 bra.w $6e48
text_suppressed:
 move.l (sp)+,d0
 rts

render_step:
 move.l #8,104(a3)
render_next:
 ; No OS file calls, no allocation, and no whole-panel redraw on this path.
 move.l -520(a4),a6
 jsr -48(a6)
 and.l #$ffff,d0
 cmp.l #$ff,d0
 bne render_done
 move.l 84(a3),d6
 move.l 4(a3),a0
 move.l 8(a0),a0
 move.l 20(a0),a0
 move.l d6,d0
 lsl.l #2,d0
 move.l (a0,d0.l),d5
 move.l d5,a0
 move.l #4,8(a0)
 clr.l 4(a0)
 move.l d6,d0
 subq.l #2,d0
 cmp.l 20(a3),d0
 bhs paint_result
 move.l 80(a3),a0
 addq.l #1,a0 ; skip Q prefix
 move.l a0,d4
 moveq #0,d7
 moveq #0,d3
row_length:
 move.b (a0)+,d0
 cmp.b #10,d0
 beq row_ready
 cmp.b #9,d0
 bne row_byte
 move.l d7,d3
row_byte:
 addq.l #1,d7
 bra row_length
row_ready:
 move.l a0,80(a3)
 move.l d5,a0
 move.l (a0),-(sp)
 move.l d4,-(sp)
 move.l d7,-(sp)
 bsr.w $9c10
 lea 12(sp),sp
 lea state(pc),a3
 move.l d5,a0
 move.l #2,8(a0)
 move.l (a0),a1
 clr.b (a1,d3.l)
 move.w d3,-2(a1)
 addq.l #1,d3
 sub.l d3,d7
 cmp.l #30,d7
 bls row_alias
 moveq #30,d7
row_alias:
 swap d3
 move.w d7,d3
 move.l d3,4(a0)
paint_result:
 bsr render_item
 lea state(pc),a3
 move.l 4(a3),a0
 moveq #0,d0
 move.w 42(a0),d0
 move.l d6,d1
 sub.l d0,d1
 bmi result_row_updated
 moveq #0,d0
 move.w 38(a0),d0
 cmp.l d0,d1
 bhs result_row_updated
 move.l d1,-(sp)
 move.l d1,-(sp)
 move.l (a0),a1
 move.l 28(a1),a1
 jsr (a1)
 addq.l #8,sp
 lea state(pc),a3
result_row_updated:
 addq.l #1,84(a3)
 move.l 84(a3),d0
 cmp.l 100(a3),d0
 blo render_more
 clr.l 64(a3)
 move.l 20(a3),96(a3)
 move.l 68(a3),72(a3)
 move.l #1,88(a3)
 bra render_done
render_more:
 move.l 4(a3),a0
 moveq #0,d0
 move.w 38(a0),d0
 cmp.l 84(a3),d0
 bhi render_done
 subq.l #1,104(a3)
 bne render_next
render_done:
 rts

; d5=item, d6=absolute row. Paint one fixed mask row, preserving those inputs.
render_item:
 move.l 4(a3),a2
 move.l 20(a2),a0
 moveq #0,d4
 move.w 20(a0),d4
 move.l 4(a2),a0
 add.w 26(a0),d4
 move.l d4,d0
 mulu.w d6,d0
 moveq #0,d1
 move.w 34(a2),d1
 cmp.l d1,d0
 bhs painted_row
 move.l 24(a2),a1
 move.l -52(a4),a6
 moveq #0,d0
 jsr -342(a6)
 moveq #0,d0
 move.l d4,d1
 mulu.w d6,d1
 moveq #0,d2
 move.w 32(a2),d2
 subq.l #1,d2
 move.l d1,d3
 add.l d4,d3
 subq.l #1,d3
 move.l 24(a2),a1
 jsr -306(a6)
 cmp.l #1,d6
 beq painted_row
 move.l d5,a0
 move.l 4(a0),d0
 and.l #$ffff,d0
 beq painted_row
 moveq #1,d0
 move.l 24(a2),a1
 jsr -342(a6)
 move.l 20(a2),a0
 moveq #0,d0
 move.w 24(a0),d0
 moveq #0,d1
 move.w 26(a0),d1
 move.l d4,d2
 mulu.w d6,d2
 add.l d2,d1
 addq.l #1,d1
 move.l 24(a2),a1
 jsr -240(a6)
 move.l d5,a0
 move.l 4(a0),d0
 move.l (a0),a0
 move.l 24(a2),a1
 bsr cursor_text
 tst.l d6
 bne painted_row
 lea state(pc),a3
 tst.l 16(a3)
 bne painted_row
 moveq #0,d0
 move.w 40(a2),d0
 sub.l #13,d0
 mulu.w 44(a2),d0
 move.l 20(a2),a0
 add.w 24(a0),d0
 moveq #0,d1
 move.w 26(a0),d1
 addq.l #1,d1
 move.l 24(a2),a1
 jsr -240(a6)
 lea hint(pc),a0
 moveq #13,d0
 move.l 24(a2),a1
 jsr -60(a6)
painted_row:
 rts

clear_preview:
 ; Cancelled work cannot replace these cleared areas. Do not request an
 ; empty item: the native empty-item path is the Favorites fallback.
 move.l 4(a3),a2
 move.l 16(a2),a1
 move.l 4(a1),a0
 moveq #0,d1
 move.b 5(a0),d1
 moveq #1,d0
 lsl.l d1,d0
 subq.l #2,d0 ; reserved black: 254 at depth 8, 14 at depth 4
 move.l -52(a4),a6
 jsr -342(a6)
 move.l 4(a2),a0
 moveq #0,d0
 move.w 38(a0),d0
 moveq #0,d1
 move.w 40(a0),d1
 move.l #639,d2
 move.l d1,d3
 move.l 20(a2),a0
 cmp.w #10,20(a0)
 blo clear_medres
 add.l #279,d3
 bra clear_image
clear_medres:
 add.l #127,d3
clear_image:
 move.l 16(a2),a1
 jsr -306(a6)
 ; Reuse the launcher's clear_text method: its hi-res renderer restores
 ; this rectangle from the skin instead of covering its artwork with a pen.
 move.l a2,a0
 move.l (a0),a1
 move.l 8(a1),a1
 jsr (a1)
 lea state(pc),a3
 rts

; The cursor lives in a cached bitmap: focus changes must repaint that row.
sync_cursor:
 movem.l d0-d7/a0-a6,-(sp)
 lea state(pc),a3
 move.l 4(a3),a0
 moveq #0,d7
 cmp.w #0,36(a0)
 bne cursor_focus_known
 moveq #1,d7
cursor_focus_known:
 cmp.l 92(a3),d7
 beq cursor_sync_done
 move.l d7,92(a3)
 move.l 8(a0),a0
 move.l 20(a0),a0
 move.l (a0),d5
 moveq #0,d6
 bsr render_item
 lea state(pc),a3
 pea 0.w
 pea 0.w
 move.l 4(a3),a0
 move.l (a0),a1
 move.l 28(a1),a1
 jsr (a1)
 addq.l #8,sp
cursor_sync_done:
 movem.l (sp)+,d0-d7/a0-a6
 rts

; Native launch state must never persist the RAM search placeholders.
; Return Home after a game; ordinary category launches keep their position.
serialize_search:
 lea state(pc),a0
 tst.l (a0)
 beq native_serialize
 move.l d4,a0
 move.l 4(a0),a0
 move.l 4(a0),-(sp)
 pea 0.w
 pea 0.w
 pea 0.w
 lea serialize_search(pc),a1
 adda.l #$5252-serialize_search,a1
 jmp (a1)
native_serialize:
 move.l d4,a0
 move.l 8(a0),a0
 lea native_serialize(pc),a1
 adda.l #$522c-native_serialize,a1
 jmp (a1)

; Recover menu-position files saved by earlier experimental search binaries.
reload_guard:
 movem.l d0-d7/a0-a6,-(sp)
 lea state(pc),a3
 tst.l (a3)
 bne native_reload
 move.l a0,d5
 move.l 8(a0),a0
 move.l 8(a0),a2
 lea recovery_path(pc),a1
check_saved_path:
 move.b (a1)+,d0
 beq saved_path_end
 cmp.b (a2)+,d0
 bne native_reload
 bra check_saved_path
saved_path_end:
 tst.b (a2)
 beq recover_home
 cmp.b #'/',(a2)
 bne native_reload
recover_home:
 move.l d5,a0
 move.l 8(a0),a0
 clr.l 12(a0)
 move.l 4(a0),a1
 move.l 4(a1),-(sp)
 move.l (a0),a1
 move.l 32(a1),a1
 jsr (a1)
 addq.l #4,sp
 clr.l 64(sp)
 clr.l 68(sp)
 clr.l 72(sp)
native_reload:
 movem.l (sp)+,d0-d7/a0-a6
 link a5,#0
 movem.l d5-d7,-(sp)
 bra.w $6548
recovery_path: dc.b 'RAM:AVSSearch',0
 even

; Short queries invalidate all items immediately, then erase the mask in one
; blit and repaint only the visible result area. No pending row jobs remain.
clear_results:
 lea state(pc),a3
 move.l 96(a3),d7
 clr.l 20(a3)
 clr.l 52(a3)
 clr.l 64(a3)
 clr.l 72(a3)
 clr.l 96(a3)
 move.l #1,88(a3)
 tst.l d7
 beq cleared_results
 move.l 4(a3),a2
 move.l 8(a2),a0
 move.l 20(a0),a0
 lea 8(a0),a0
 moveq #99,d0
clear_slot:
 move.l (a0)+,a1
 clr.l 4(a1)
 move.l #4,8(a1)
 dbra d0,clear_slot
 move.l 20(a2),a0
 moveq #0,d4
 move.w 20(a0),d4
 move.l 4(a2),a0
 add.w 26(a0),d4
 move.l -52(a4),a6
 moveq #0,d0
 move.l 24(a2),a1
 jsr -342(a6)
 moveq #0,d0
 move.l d4,d1
 add.l d4,d1
 moveq #0,d2
 move.w 32(a2),d2
 subq.l #1,d2
 moveq #0,d3
 move.w 34(a2),d3
 subq.l #1,d3
 move.l 24(a2),a1
 jsr -306(a6)
 moveq #0,d0
 move.w 38(a2),d0
 subq.l #1,d0
 cmp.l #2,d0
 blo cleared_results
 pea 2.w
 move.l d0,-(sp)
 move.l a2,a0
 move.l (a0),a1
 move.l 28(a1),a1
 jsr (a1)
 addq.l #8,sp
cleared_results:
 lea state(pc),a3
 rts
; AllocRaster returns uncleared Chip RAM. Text only paints its character cells,
; so recycled QR/thumbnail pixels otherwise remain in unused menu-row areas.
clear_menu_mask:
 movem.l d0-d7/a0-a6,-(sp)
 tst.l -16(a5) ; this native loop header is revisited for every text row
 bne mask_cleared ; clear only before row zero, preserving earlier rows
 move.l -12(a5),a0
 move.l 28(a0),a0
 moveq #0,d0
 move.w (a0),d0
 mulu.w 2(a0),d0
 move.l 8(a0),a1
 move.l a1,d1
 beq mask_cleared
 move.l d0,d1
 lsr.l #2,d1
 beq mask_tail
 subq.l #1,d1
mask_clear_longs:
 clr.l (a1)+
 subq.l #1,d1
 bpl mask_clear_longs
mask_tail:
 and.l #3,d0
 beq mask_cleared
mask_clear_bytes:
 clr.b (a1)+
 subq.l #1,d0
 bne mask_clear_bytes
mask_cleared:
 movem.l (sp)+,d0-d7/a0-a6
 ifd NATIVE_MASK_READY
 move.l 16(a0),d0
 endif
 bra.w OLD_MASK_READY
 include "screen_center.s"
 include "qr_zoom.s"
 cnop 0,4
state: dcb.l 27,0
query: dcb.b 64,0
prompt: dc.b 'Search: ',0
hint: dc.b '(ESC to Exit)',0
index_path: dc.b 'AVS:.search/index',0
ram_directory: dc.b 'RAM:AVSSearch',0
page_path: dc.b 'RAM:AVSSearch/',0
empty_slot: dc.b 'QAVS:',9,10,0
output_path: dc.b 'RAM:AVSSearch/.dir',0
 cnop 0,4
 dc.b 'AVSSRC26'
 dc.l PATCH_BASE
