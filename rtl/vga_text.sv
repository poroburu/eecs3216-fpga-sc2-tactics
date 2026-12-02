// Text overlay for vga_render: fixed labels in the banner and next to the Lanchester bars.
//
//   banner (rows 2..21, 8x16 characters = 5x7 glyphs doubled vertically, columns are x/8):
//     c 1..7    FOCUS / CLOSEST / ERROR           (on the banner colour)
//     c 10..17  " SW1 ON " / " SW1 OFF"           (green / dark grey field)
//     c 20..33  " TUNED 1x " / " CAUTIOUS 2x " / " RECKLESS .5x "   (grey / blue / red field)
//     c 36..47  " KEY MARINE " / " KEY ROACH "    (SW2: unit KEY0/KEY1 add or remove)
//     c 50..63  " A:<state> "  and c 65..78 " B:<state> "  (V2 only, on the squad's state colour)
//   bars (8x8 characters on the bar rows 426/439/452/465 + 1..8):
//     c 1..4    P_A / P_B / P_AB / P_E labels in the bar colour, c 73..76 the value in decimal
//
// Latency is 4 clocks from x/y to t_on/t_bg, matching vga_render's stage D registers.
import sc2fpga_pkg::*;
import font_rom::*;
module vga_text (
  input  logic        clk,
  input  logic [9:0]  x, y,
  input  logic        policy, error, v2_mode, regroup_en,
  input  logic [1:0]  state_a, state_b,
  input  logic        last_a, last_b, cautious, reckless, key_roach,
  input  logic [11:0] p_a, p_b, p_ab, p_e,
  input  logic [11:0] col_a, col_b,
  output logic        t_on, t_bg,          // glyph pixel / field background at this pixel
  output logic [11:0] t_fg, t_bgc
);
  // ---------------- decimal values for the bar labels (double dabble, one value per 13 clocks) ------
  logic [1:0]  bsel = '0;                  // power-up values (no reset needed: the loop is free-running)
  logic [3:0]  bcnt = '0;
  logic [11:0] bsh;
  logic [15:0] bbcd;
  logic [15:0] dig [4];
  logic [11:0] bval;
  logic [15:0] badj;
  logic [27:0] bnext;
  always_comb begin
    case (bsel)
      2'd0: bval = p_a; 2'd1: bval = p_b; 2'd2: bval = p_ab; default: bval = p_e;
    endcase
    for (int i = 0; i < 4; i++)
      badj[4*i +: 4] = (bbcd[4*i +: 4] >= 4'd5) ? bbcd[4*i +: 4] + 4'd3 : bbcd[4*i +: 4];
    bnext = {badj, bsh} << 1;
  end
  always_ff @(posedge clk) begin
    if (bcnt == 4'd0) begin
      bsh <= bval; bbcd <= '0; bcnt <= 4'd12;
    end else begin
      {bbcd, bsh} <= bnext;
      bcnt <= bcnt - 4'd1;
      if (bcnt == 4'd1) begin dig[bsel] <= bnext[27:12]; bsel <= bsel + 2'd1; end
    end
  end

  function automatic logic [8*11-1:0] st_str(input logic [1:0] st, input logic last);
    if (last) st_str = "LAST STAND ";
    else case (st)
      SQ_ATTACK:   st_str = "ATTACK     ";
      SQ_REGROUP:  st_str = "REGROUP    ";
      SQ_FALLBACK: st_str = "FALLBACK   ";
      SQ_HOLD:     st_str = "HOLD       ";
    endcase
  endfunction

  // ---------------- stage 0 (comb): which character, colours ----------------
  logic [6:0]  c;
  logic [7:0]  ch0;
  logic [2:0]  row0;
  logic        in0, bg0;
  logic [11:0] fg0, bgc0;
  always_comb begin
    logic [8*14-1:0] s14;
    logic [8*12-1:0] s12;
    logic [8*8-1:0]  s8;
    logic [8*7-1:0]  s7;
    logic [8*4-1:0]  s4;
    logic [9:0]      ry;
    logic [1:0]      bar;
    logic            on_bar;
    logic [15:0]     dv;
    logic [3:0]      d;
    c = x[9:3];
    ch0 = 8'h20; row0 = '0; in0 = 1'b0; bg0 = 1'b0; fg0 = 12'h000; bgc0 = 12'h000;
    s14 = '0; s12 = '0; s8 = '0; s7 = '0; s4 = '0; d = '0;
    if (y >= 10'd2 && y <= 10'd21) begin
      // banner: glyph rows 4..19, two scan lines per glyph row
      in0  = (y >= 10'd4 && y <= 10'd19);
      row0 = 3'((y - 10'd4) >> 1);
      if (c >= 7'd1 && c <= 7'd7) begin
        s7  = error ? "ERROR  " : (policy ? "FOCUS  " : "CLOSEST");
        ch0 = s7[8 * (7 - 32'(c)) +: 8];
      end else if (c >= 7'd10 && c <= 7'd17) begin
        s8  = regroup_en ? " SW1 ON " : " SW1 OFF";
        ch0 = s8[8 * (17 - 32'(c)) +: 8];
        bg0 = 1'b1; bgc0 = regroup_en ? 12'h0F0 : 12'h333; fg0 = regroup_en ? 12'h000 : 12'hFFF;
      end else if (c >= 7'd20 && c <= 7'd33) begin
        s14 = cautious ? " CAUTIOUS 2x  " : reckless ? " RECKLESS .5x " : " TUNED 1x     ";
        ch0 = s14[8 * (33 - 32'(c)) +: 8];
        bg0 = 1'b1; bgc0 = cautious ? 12'h38F : reckless ? 12'hF22 : 12'h888;
        fg0 = (cautious || reckless) ? 12'hFFF : 12'h000;
      end else if (c >= 7'd36 && c <= 7'd47) begin
        s12 = key_roach ? " KEY ROACH  " : " KEY MARINE ";
        ch0 = s12[8 * (47 - 32'(c)) +: 8];
        bg0 = 1'b1; bgc0 = key_roach ? 12'hF33 : 12'h2F4; fg0 = 12'h000;
      end else if (v2_mode && c >= 7'd50 && c <= 7'd63) begin
        s14 = {" A:", st_str(state_a, last_a)};
        ch0 = s14[8 * (63 - 32'(c)) +: 8];
        bg0 = 1'b1; bgc0 = col_a; fg0 = (!last_a && state_a == SQ_FALLBACK) ? 12'hFFF : 12'h000;
      end else if (v2_mode && c >= 7'd65 && c <= 7'd78) begin
        s14 = {" B:", st_str(state_b, last_b)};
        ch0 = s14[8 * (78 - 32'(c)) +: 8];
        bg0 = 1'b1; bgc0 = col_b; fg0 = (!last_b && state_b == SQ_FALLBACK) ? 12'hFFF : 12'h000;
      end else in0 = 1'b0;
    end else begin
      // bar rows: 426, 439, 452, 465; glyph rows at +1..+8
      on_bar = 1'b0; bar = '0; ry = '0;
      for (int k = 0; k < 4; k++)
        if (y >= 10'(427 + 13 * k) && y <= 10'(434 + 13 * k)) begin
          on_bar = 1'b1; bar = 2'(k); ry = y - 10'(427 + 13 * k);
        end
      row0 = ry[2:0];
      dv = dig[bar];
      if (on_bar && c >= 7'd1 && c <= 7'd4) begin
        case (bar)
          2'd0: begin s4 = "P_A "; fg0 = col_a; end
          2'd1: begin s4 = "P_B "; fg0 = col_b; end
          2'd2: begin s4 = "P_AB"; fg0 = 12'h4FF; end
          default: begin s4 = "P_E "; fg0 = 12'hF33; end
        endcase
        ch0 = s4[8 * (4 - 32'(c)) +: 8];
        in0 = 1'b1;
      end else if (on_bar && c >= 7'd73 && c <= 7'd76) begin
        d = dv[4 * (76 - 32'(c)) +: 4];
        // blank leading zeros, always show the units digit
        if (c == 7'd76 || (c == 7'd75 && dv[15:4] != 0) || (c == 7'd74 && dv[15:8] != 0) || (c == 7'd73 && dv[15:12] != 0))
          ch0 = 8'h30 + {4'h0, d};
        fg0 = 12'hFFF; in0 = 1'b1;
      end
    end
  end

  // ---------------- stage 1: register character; stage 2: glyph lookup; stages 3-4: align ----------
  logic [7:0]  ch1;  logic [2:0] row1, bit1; logic in1, bg1; logic [11:0] fg1, bgc1;
  logic        on2, bg2; logic [11:0] fg2, bgc2;
  logic        on3, bg3; logic [11:0] fg3, bgc3;
  always_ff @(posedge clk) begin
    logic [7:0] rb;
    ch1 <= ch0; row1 <= row0; bit1 <= x[2:0]; in1 <= in0; bg1 <= bg0; fg1 <= fg0; bgc1 <= bgc0;
    rb = font_row(ch1, row1);
    on2 <= in1 && rb[3'd7 - bit1]; bg2 <= bg1; fg2 <= fg1; bgc2 <= bgc1;
    on3 <= on2; bg3 <= bg2; fg3 <= fg2; bgc3 <= bgc2;
    t_on <= on3; t_bg <= bg3; t_fg <= fg3; t_bgc <= bgc3;
  end
endmodule
