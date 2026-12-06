// PondIQ Tinkercad import geometry. Units: mm. Visual concept only.
// Export with: openscad -o file.stl -D 'PART="installation"' pondiq_tinkercad_import.scad
// PART may be installation, base, or lid.
$fn=32;
PART="installation";
W=220; D=160; H=86; WALL=3; BOTTOM=4;
module rounded_box(x,y,z,r=8){ hull() for(ix=[r,x-r],iy=[r,y-r]) translate([ix,iy,0]) cylinder(h=z,r=r); }
module base(){ difference(){ rounded_box(W,D,H,8); translate([WALL,WALL,BOTTOM]) rounded_box(W-2*WALL,D-2*WALL,H+2,6); translate([74,-1,H-46]) cube([72,WALL+2,31]); for(x=[W/2-48,W/2-24,W/2,W/2+24]) translate([x,-1,H-12]) rotate([-90,0,0]) cylinder(h=WALL+2,r=2.7); for(x=[12,W-12],y=[12,D-12]) translate([x,y,H-12]) cylinder(h=14,r=2.1); for(x=[W/2-72,W/2-36,W/2,W/2+36,W/2+72]) translate([x,D/2,-.5]) cylinder(h=BOTTOM+1,r=10); } }
module lid(){ difference(){ union(){ rounded_box(W,D,4,8); translate([3.45,3.45,-8]) difference(){ cube([213.1,153.1,8]); translate([2,2,-1]) cube([209.1,149.1,10]); } } for(x=[12,W-12],y=[12,D-12]) translate([x,y,-8.5]) cylinder(h=13,r=2.2); translate([W/2-42,24,2.8]) cube([84,42,2]); } }
module cable(a,b,r=1.3){ hull(){ translate(a) sphere(r); translate(b) sphere(r); } }
module enclosure(){ translate([12,17,60]) scale([.4,.4,.4]) { base(); translate([0,0,H]) lid(); } }
module probe(x){ translate([x,112,-18]) cylinder(h=54,r=2.5); translate([x,112,36]) cylinder(h=9,r=4); translate([x,112,45]) cylinder(h=5,r=3); translate([x,112,-18]) cylinder(h=3,r=3.5); }
module installation(){
  // Pond water volume and bed.
  translate([0,0,-30]) cube([300,180,38]); translate([0,0,-33]) cube([300,180,3]);
  // Service bank.
  translate([0,180,0]) cube([300,28,12]);
  // Controller support pole and mounting plate.
  translate([55,45,8]) cylinder(h=92,r=4); translate([43,43,8]) cube([24,4,10]);
  enclosure();
  // DO, temperature, pH, EC/TDS probe placeholders.
  probe(115); probe(150); probe(185); probe(220);
  cable([92,55,78],[115,112,55]); cable([92,55,76],[150,112,55]);
  cable([92,55,74],[185,112,55]); cable([92,55,72],[220,112,55]);
  // Aerator and float rails (nonfunctional placeholder).
  translate([245,68,8]) cube([38,38,8]);
  translate([251,74,16]) rotate([0,90,0]) cylinder(h=28,r=8);
  translate([245,93,18]) cube([8,5,20]); translate([275,93,18]) cube([5,5,20]);
  translate([241,65,8]) cube([46,4,6]); translate([241,105,8]) cube([46,4,6]);
  // Optional solar panel and battery block.
  translate([236,137,18]) rotate([0,-18,0]) cube([48,3,34]);
  translate([234,136,10]) cube([3,3,24]); translate([280,136,10]) cube([3,3,24]);
  translate([242,141,4]) cube([35,20,12]);
}
if(PART=="base") base();
else if(PART=="lid") lid();
else installation();
