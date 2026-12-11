<?php
// Archen staging test data (hamberweb). Safe to remove after testing.
$mk = function ( $tax, $name, $slug, $col ) {
	$t  = term_exists( $slug, $tax ) ?: wp_insert_term( $name, $tax, [ 'slug' => $slug ] );
	$id = (int) ( is_array( $t ) ? $t['term_id'] : $t );
	if ( $col ) { update_term_meta( $id, 'archen_swatch_color', $col ); }
	return $id;
};
$v  = $mk( 'pa_fabric', 'مخمل (تست)', 'zz-velvet', '' );
$l  = $mk( 'pa_fabric', 'کتان (تست)', 'zz-linen', '' );
$c1 = $mk( 'pa_color', 'زمردی (تست)', 'zz-emerald', '#0f7a5c' );
$c2 = $mk( 'pa_color', 'سرمه‌ای (تست)', 'zz-navy', '#2b3f73' );
$c3 = $mk( 'pa_color', 'شیری (تست)', 'zz-cream', '#e9e2d4' );
update_term_meta( $c1, 'archen_fabric', $v );
update_term_meta( $c2, 'archen_fabric', $v );
update_term_meta( $c3, 'archen_fabric', $l );
$w = $mk( 'pa_leg', 'چوبی (تست)', 'zz-wood', 'linear-gradient(135deg,#8a5634,#3f2716)' );
$b = $mk( 'pa_leg', 'مشکی (تست)', 'zz-black', 'linear-gradient(135deg,#555,#111)' );

$attr = function ( $tax, $ids ) {
	$x = new WC_Product_Attribute();
	$x->set_id( wc_attribute_taxonomy_id_by_name( $tax ) );
	$x->set_name( $tax );
	$x->set_options( $ids );
	$x->set_visible( true );
	$x->set_variation( true );
	return $x;
};
$p = new WC_Product_Variable();
$p->set_name( 'محصول آزمایشی - حذف شود' );
$p->set_status( 'private' );
$p->set_attributes( [ $attr( 'pa_fabric', [ $v, $l ] ), $attr( 'pa_color', [ $c1, $c2, $c3 ] ), $attr( 'pa_leg', [ $w, $b ] ) ] );
$pid = $p->save();
$combos = [
	[ 'zz-velvet', 'zz-emerald', 'zz-wood', 48500000 ],
	[ 'zz-velvet', 'zz-emerald', 'zz-black', 49300000 ],
	[ 'zz-velvet', 'zz-navy', 'zz-wood', 48500000 ],
	[ 'zz-velvet', 'zz-navy', 'zz-black', 49300000 ],
	[ 'zz-linen', 'zz-cream', 'zz-wood', 46500000 ],
	[ 'zz-linen', 'zz-cream', 'zz-black', 47300000 ],
];
foreach ( $combos as $c ) {
	$var = new WC_Product_Variation();
	$var->set_parent_id( $pid );
	$var->set_attributes( [ 'pa_fabric' => $c[0], 'pa_color' => $c[1], 'pa_leg' => $c[2] ] );
	$var->set_regular_price( (string) $c[3] );
	$var->set_stock_status( 'instock' );
	$var->save();
}
WC_Product_Variable::sync( $pid );
echo 'product ' . $pid . ' ' . get_permalink( $pid ) . "\n";
