/*
 * PondIQ controller enclosure - parametric visual reference model
 * Units: millimetres. Not a certified enclosure or manufacturing drawing.
 *
 * Open in OpenSCAD. Set PART to "base", "lid", or "assembly".
 * Press F6 (Render), then File > Export > Export as STL.
 * Export base and lid separately, then import both STL files into Tinkercad 3D Design.
 *
 * Envelope: 220 x 160 x 86 mm base, plus 4 mm lid.
 * Validate actual PCB, glands, display, connectors, thermal design and IP rating
 * before fabrication. All internal boards are generic volume placeholders.
 */
PART = "assembly"; // [base,lid,assembly]
$fn = 48;
W = 220; D = 160; H = 86;
WALL = 3; BOTTOM = 4; CORNER = 8;
LID_T = 4; LIP_H = 8; LIP_CLEAR = 0.45;

module rounded_box(x,y,z,r) {
  hull() for (ix=[r,x-r], iy=[r,y-r])
    translate([ix,iy,0]) cylinder(h=z,r=r);
}

module mounting_ear(xpos,ypos) {
  translate([xpos,ypos,0]) difference() {
    hull() {
      cylinder(h=5,r=10);
      translate([12,0,0]) cylinder(h=5,r=10);
    }
    translate([6,0,-0.5]) cylinder(h=6,r=2.8);
  }
}

module base() {
  difference() {
    union() {
      rounded_box(W,D,H,CORNER);
      mounting_ear(-2,16); mounting_ear(W-10,16);
      mounting_ear(-2,D-16); mounting_ear(W-10,D-16);
    }
    translate([WALL,WALL,BOTTOM])
      rounded_box(W-2*WALL,D-2*WALL,H+2,CORNER-2);
    // Front-panel display window and four status apertures.
    translate([W/2-36,-1,H-46]) cube([72,WALL+2,31]);
    for (x=[W/2-48,W/2-24,W/2,W/2+24])
      translate([x,-1,H-12]) rotate([-90,0,0]) cylinder(h=WALL+2,r=2.7);
    // Lid fastener bores.
    for (x=[12,W-12], y=[12,D-12])
      translate([x,y,H-12]) cylinder(h=14,r=2.1);
    // Five cable gland openings on lower face.
    for (x=[W/2-72,W/2-36,W/2,W/2+36,W/2+72])
      translate([x,D/2,-0.5]) cylinder(h=BOTTOM+1,r=10);
  }
  // Generic internal PCB stand-offs.
  for (x=[22,W-22], y=[28,D-28])
    translate([x,y,BOTTOM]) difference() {
      cylinder(h=9,r=5);
      translate([0,0,-0.5]) cylinder(h=10,r=1.5);
    }
}

module lid() {
  difference() {
    union() {
      rounded_box(W,D,LID_T,CORNER);
      translate([WALL+LIP_CLEAR,WALL+LIP_CLEAR,-LIP_H])
        difference() {
          cube([W-2*(WALL+LIP_CLEAR),D-2*(WALL+LIP_CLEAR),LIP_H]);
          translate([2,2,-1])
            cube([W-2*(WALL+LIP_CLEAR)-4,D-2*(WALL+LIP_CLEAR)-4,LIP_H+2]);
        }
    }
    for (x=[12,W-12], y=[12,D-12])
      translate([x,y,-LIP_H-0.5]) cylinder(h=LIP_H+LID_T+1,r=2.2);
    translate([W/2-42,24,LID_T-1.2]) cube([84,42,2]);
  }
}

module mock_board(x,y,z,sx,sy,sz) {
  color([0.08,0.18,0.22]) translate([x,y,z]) cube([sx,sy,sz]);
  color([0.18,0.28,0.30])
    for (px=[x+5,x+sx-5], py=[y+5,y+sy-5])
      translate([px,py,z+sz]) cylinder(h=2,r=2);
}

module internal_layout() {
  // Generic ESP32 development-board envelope (not a verified footprint).
  mock_board(70,38,BOTTOM+10,58,28,2);
  // Sensor-interface board and protected low-voltage power module.
  mock_board(18,78,BOTTOM+10,72,42,2);
  mock_board(145,82,BOTTOM+10,48,32,2);
  // Terminal block and isolated switching-interface placeholders.
  color([0.08,0.35,0.22]) translate([104,24,BOTTOM+10]) cube([82,18,15]);
  color([0.10,0.24,0.58]) translate([145,28,BOTTOM+10]) cube([34,34,20]);
  // Display module behind the front cutout.
  color([0.03,0.12,0.08]) translate([W/2-32,3,H-43]) cube([64,3,24]);
}

module assembly() {
  color([0.72,0.76,0.75,0.35]) base();
  internal_layout();
  color([0.65,0.82,0.82,0.45]) translate([0,0,H+14]) lid();
}

if (PART == "base") base();
else if (PART == "lid") lid();
else assembly();
