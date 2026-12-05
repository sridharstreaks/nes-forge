; Independent top-down room called through the scene bank entry point.
; The host reserves $00/$01/$03 as scratch and $0740–$0747 for the scene.
scene = $0740
position = $0741
core = $0742
cooldown = $0743
room_id = $0744
patrol_position = $0745
patrol_direction = $0746
patrol_clock = $0747
entry:
    lda #1
    sta scene
    sta core
    lda #spawn
    sta position
    lda #room_number
    sta room_id
    lda #patrol_left
    sta patrol_position
    lda #0
    sta $2001
    sta cooldown
    sta patrol_direction
    sta patrol_clock
    lda #<stage_image
    sta $00
    lda #>stage_image
    sta $01
    jsr frame_image
    bit $2002
    lda #$3f
    sta $2006
    lda #1
    sta $2006
    ldx #0
set_colors:
    lda stage_colors,x
    sta $2007
    inx
    cpx #3
    bne set_colors
    lda #0
    sta $2006
    sta $2006
    sta $2005
    sta $2005
    ldx #0
    stx $2003
    lda #$ff
hide_sprites:
    sta $2004
    inx
    bne hide_sprites
    jsr vblank
    jsr draw_player
    lda #$1e
    sta $2001
wait_release:
    jsr vblank
    jsr controller
    lda $03
    and #$0f
    bne wait_release
stage_loop:
    jsr vblank
    jsr move_patrol
    jsr controller
    lda cooldown
    beq move
    dec cooldown
    jmp refresh
move:
    lda $03
    and #$0f
    bne directional
    jmp refresh
directional:
    lda #4
    sta cooldown
    lda $03
    and #1
    beq test_left
    lda position
    clc
    adc #1
    jmp enter_cell
test_left:
    lda $03
    and #2
    beq test_down
    lda position
    sec
    sbc #1
    jmp enter_cell
test_down:
    lda $03
    and #4
    beq go_up
    lda position
    clc
    adc #12
    jmp enter_cell
go_up:
    lda position
    sec
    sbc #12
enter_cell:
    tay
    lda stage_cells,y
    cmp #5
    beq refresh
    cmp #13
    bne safe_cell
    lda #spawn
    sta position
    jmp refresh
safe_cell:
    sty position
    cmp #21
    bne test_exit
    lda #0
    sta core
    bit $2002
    lda #>core_tile
    sta $2006
    lda #<core_tile
    sta $2006
    lda #1
    sta $2007
    lda #0
    sta $2005
    sta $2005
    jmp refresh
test_exit:
    cmp #9
    bne refresh
    lda core
    bne refresh
    lda #0
    sta $2001
    lda #2
    sta scene
    rts
refresh:
    lda position
    cmp patrol_position
    bne redraw
    lda #spawn
    sta position
redraw:
    jsr draw_player
    jmp stage_loop
move_patrol:
    lda patrol_position
    cmp #$ff
    beq patrol_done
    inc patrol_clock
    lda patrol_clock
    and #$0f
    bne patrol_done
    lda patrol_direction
    bne going_left
    inc patrol_position
    lda patrol_position
    cmp #patrol_right
    bne patrol_done
    inc patrol_direction
    rts
going_left:
    dec patrol_position
    lda patrol_position
    cmp #patrol_left
    bne patrol_done
    dec patrol_direction
patrol_done:
    rts
draw_player:
    ldx #0
    stx $2003
    ldy position
    lda player_y,y
    sta $2004
    lda #17
    sta $2004
    lda #0
    sta $2004
    lda player_x,y
    sta $2004
    ldy patrol_position
    cpy #$ff
    beq sprites_done
    lda player_y,y
    sta $2004
    lda #23
    sta $2004
    lda #1
    sta $2004
    lda player_x,y
    sta $2004
sprites_done:
    rts
