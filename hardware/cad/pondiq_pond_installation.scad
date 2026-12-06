/*
 * PondIQ pond-side installation concept model for Tinkercad 3D Design.
 * Units: mm, reduced presentation scale (not a fabrication drawing).
 * Export as STL from OpenSCAD and import into Tinkercad.
 *
 * Includes pond surface, pole-mounted controller enclosure, four sensor probes,
 * cable representations, aerator/motor placeholder, and optional solar panel.
 * Shapes are visual placeholders. No electrical or mechanical ratings implied.
 */
$fn = 28;

module cable_between(a,b,r=1.2) {
  hull() {
    translate(a) sphere(r=r);
    translate(b) sphere(r=r);
  }
}

module pond() {
  color([0.10,0.43,0.50,0.35]) translate([0,0,-30]) cube([300,180,38]);
  color([0.35,0.29,0.18]) translate([0,0,-33]) cube([300,180,3]);
  // Bank / service walkway.
  color([0.55,0.48,0.34]) translate([0,180,0]) cube([300,28,12]);
}

module support_pole() {
  color([0.40,0.43,0.43]) translate([55,45,8]) cylinder(h=92,r=4);
  color([0.34,0.37,0.37]) translate([43,43,8]) cube([24,4,10]);
}

module controller_box() {
  // 0.40 scale of the separate 220 x 160 mm enclosure concept.
  translate([12,17,60]) scale([0.40,0.40,0.40]) {
    color([0.68,0.73,0.73]) base();
    color([0.10,0.22,0.23]) translate([0,0,H]) lid();
    color([0.03,0.12,0.08]) translate([W/2-32,3,H-43]) cube([64,3,24]);
  }
}

module base() {
  difference() {
    cube([220,160,86]);
    translate([3,3,4]) cube([214,154,84]);
    translate([74,-1,40]) cube([72,5,31]);
  }
}

module lid() {
  cube([220,160,4]);
}

module probe(x, labelColor=[0.1,0.5,0.7]) {
  // Probe is suspended from a cable; tip is below the pond surface.
  color([0.15,0.18,0.19]) translate([x,112,-18]) cylinder(h=54,r=2.5);
  color(labelColor) translate([x,112,36]) cylinder(h=9,r=4);
  color([0.20,0.23,0.24]) translate([x,112,45]) cylinder(h=5,r=3);
  color([0.12,0.14,0.15]) translate([x,112,-18]) cylinder(h=3,r=3.5);
}

module aerator() {
  // Nonfunctional visual placeholder for a floating aerator assembly.
  color([0.15,0.32,0.53]) translate([245,68,8]) cube([38,38,8]);
  color([0.12,0.26,0.43]) translate([251,74,16]) rotate([0,90,0]) cylinder(h=28,r=8);
  color([0.72,0.75,0.76]) translate([245,93,18]) cube([8,5,20]);
  color([0.10,0.19,0.29]) translate([275,93,18]) cube([5,5,20]);
  color([0.22,0.42,0.58]) translate([264,92,18]) rotate([90,0,0]) cylinder(h=12,r=3);
  // Float pontoons.
  color([0.86,0.88,0.86]) translate([241,65,8]) cube([46,4,6]);
  color([0.86,0.88,0.86]) translate([241,105,8]) cube([46,4,6]);
}

module optional_solar() {
  color([0.28,0.33,0.39]) translate([236,137,18]) rotate([0,-18,0]) cube([48,3,34]);
  color([0.72,0.72,0.68]) translate([234,136,10]) cube([3,3,24]);
  color([0.72,0.72,0.68]) translate([280,136,10]) cube([3,3,24]);
  color([0.12,0.14,0.16]) translate([242,141,4]) cube([35,20,12]);
}

module installation() {
  pond();
  support_pole();
  controller_box();
  probe(115,[0.10,0.47,0.75]);  // dissolved oxygen
  probe(150,[0.70,0.70,0.72]);  // temperature
  probe(185,[0.85,0.57,0.12]);  // pH
  probe(220,[0.10,0.55,0.35]);  // EC/TDS
  // Separate low-voltage sensor cable representations.
  cable_between([92,55,78],[115,112,55],1.1);
  cable_between([92,55,76],[150,112,55],1.1);
  cable_between([92,55,74],[185,112,55],1.1);
  cable_between([92,55,72],[220,112,55],1.1);
  aerator();
  optional_solar();
}

installation();
