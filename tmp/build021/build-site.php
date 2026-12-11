<?php
/**
 * Archen staging build (hamberweb). Run with: wp eval-file build-site.php
 * Idempotent: re-running updates the same media, products, pages and templates.
 * Sample products/prices are placeholders from the approved phase-1 design.
 */
require_once ABSPATH . 'wp-admin/includes/image.php';
require_once ABSPATH . 'wp-admin/includes/file.php';
require_once ABSPATH . 'wp-admin/includes/media.php';

$IMG = ABSPATH . 'demo/img/';
$log = function ( $m ) { echo $m . "\n"; };

/* ---------- media ---------- */
$media = function ( string $rel ) use ( $IMG ) {
	$found = get_posts( [ 'post_type' => 'attachment', 'meta_key' => '_aw_src', 'meta_value' => $rel, 'numberposts' => 1, 'fields' => 'ids', 'post_status' => 'any' ] );
	if ( $found ) { return (int) $found[0]; }
	$src = $IMG . $rel;
	if ( ! file_exists( $src ) ) { echo "missing $src\n"; return 0; }
	$tmp = wp_tempnam( basename( $src ) );
	copy( $src, $tmp );
	$id = media_handle_sideload( [ 'name' => str_replace( '/', '-', $rel ), 'tmp_name' => $tmp ], 0 );
	if ( is_wp_error( $id ) ) { echo 'media error ' . $rel . ': ' . $id->get_error_message() . "\n"; return 0; }
	update_post_meta( $id, '_aw_src', $rel );
	return (int) $id;
};
$m = fn( $rel ) => [ 'id' => $media( $rel ), 'url' => wp_get_attachment_url( $media( $rel ) ), 'source' => 'library' ];

/* ---------- terms ---------- */
$term = function ( string $tax, string $slug, string $name, array $meta = [] ) {
	$t  = get_term_by( 'slug', $slug, $tax );
	if ( $t ) {
		$id = $t->term_id;
	} else {
		$r  = wp_insert_term( $name, $tax, [ 'slug' => $slug ] );
		if ( is_wp_error( $r ) ) { echo "term error $tax/$slug: " . $r->get_error_message() . "\n"; return 0; }
		$id = $r['term_id'];
	}
	if ( $t && $t->name !== $name ) { wp_update_term( $id, $tax, [ 'name' => $name ] ); }
	foreach ( $meta as $k => $v ) { update_term_meta( $id, $k, $v ); }
	return (int) $id;
};
$fab = [
	'velvet'  => $term( 'pa_fabric', 'velvet', 'مخمل' ),
	'linen'   => $term( 'pa_fabric', 'linen', 'کتان' ),
	'leather' => $term( 'pa_fabric', 'leather', 'چرم' ),
];
$colors = [ // slug => [name, fabric, hex]
	'emerald' => [ 'زمردی', 'velvet', '#0f7a5c' ], 'navy' => [ 'سرمه‌ای', 'velvet', '#2b3f73' ], 'mustard' => [ 'خردلی', 'velvet', '#c08a1e' ], 'coral' => [ 'مرجانی', 'velvet', '#e66a4e' ],
	'cream' => [ 'شیری', 'linen', '#e9e2d4' ], 'grey' => [ 'طوسی', 'linen', '#9aa0a6' ], 'cognac' => [ 'کنیاکی', 'leather', '#a8693a' ],
];
$col = [];
foreach ( $colors as $slug => [ $n, $f, $hex ] ) {
	$col[ $slug ] = $term( 'pa_color', $slug, $n, [ 'archen_swatch_image' => $media( "sw/$slug.webp" ), 'archen_swatch_color' => $hex, 'archen_fabric' => $fab[ $f ] ] );
}
$legs = [ 'walnut' => [ 'چوب گردو', 'linear-gradient(135deg,#8a5634,#3f2716)', 0 ], 'gold' => [ 'فلز طلایی', 'linear-gradient(135deg,#f3d27e,#b88a2c)', 1200000 ], 'black' => [ 'فلز مشکی', 'linear-gradient(135deg,#555,#111)', 800000 ] ];
$leg = [];
foreach ( $legs as $slug => [ $n, $bg ] ) { $leg[ $slug ] = $term( 'pa_leg', $slug, $n, [ 'archen_swatch_color' => $bg ] ); }
$cats = [];
foreach ( [ 'l-sofa' => 'مبل ال', 'sofa' => 'مبل راحتی', 'armchair' => 'تک‌نفره', 'dining' => 'ناهارخوری', 'bedroom' => 'سرویس خواب' ] as $slug => $n ) { $cats[ $slug ] = $term( 'product_cat', $slug, $n ); }
$tags = [ 'bestseller' => $term( 'product_tag', 'bestseller', 'پرفروش' ), 'new' => $term( 'product_tag', 'new', 'جدید' ) ];
$log( 'terms ok' );

/* ---------- products ---------- */
$attr = function ( string $tax, array $ids, bool $var ) {
	$a = new WC_Product_Attribute();
	$a->set_id( wc_attribute_taxonomy_id_by_name( $tax ) );
	$a->set_name( $tax );
	$a->set_options( array_values( $ids ) );
	$a->set_visible( true );
	$a->set_variation( $var );
	return $a;
};
$find = function ( string $key ) {
	$ids = get_posts( [ 'post_type' => 'product', 'meta_key' => '_aw_demo', 'meta_value' => $key, 'numberposts' => 1, 'fields' => 'ids', 'post_status' => 'any' ] );
	return $ids ? (int) $ids[0] : 0;
};
$simple = function ( $key, $name, $sub, $cat, $img, $price, $colors_, $tag = '' ) use ( $find, $attr, $col, $cats, $tags, $media ) {
	$id = $find( $key );
	$p  = $id ? wc_get_product( $id ) : new WC_Product_Simple();
	$p->set_name( $name );
	$p->set_status( 'publish' );
	$p->set_catalog_visibility( 'visible' );
	$p->set_category_ids( [ $cats[ $cat ] ] );
	$p->set_tag_ids( $tag ? [ $tags[ $tag ] ] : [] );
	$p->set_image_id( $media( $img ) );
	$p->set_regular_price( $price ? (string) $price : '' );
	$p->set_short_description( 'محصول نمونه‌ی طرح. مشخصات و قیمت واقعی بعد از دریافت فهرست محصولات آرچن جایگزین می‌شود.' );
	$p->set_attributes( [ $attr( 'pa_color', array_map( fn( $c ) => $col[ $c ], $colors_ ), false ) ] );
	$p->update_meta_data( '_aw_demo', $key );
	$p->update_meta_data( '_aw_subtitle', $sub );
	return $p->save();
};

// Lavin – variable, full combinations
$lid = $find( 'lavin' );
$lav = $lid ? wc_get_product( $lid ) : new WC_Product_Variable();
$lav->set_name( 'راحتی مدل لاوین' );
$lav->set_status( 'publish' );
$lav->set_featured( true );
$lav->set_category_ids( [ $cats['sofa'] ] );
$lav->set_tag_ids( [ $tags['bestseller'] ] );
$lav->set_image_id( $media( 'sofa-green.jpg' ) );
$lav->set_short_description( 'مبل سه‌نفره با کوسن‌های پَر، دسته‌ی صاف و پایه‌ی بلند. پارچه، رنگ و پایه را انتخاب کنید؛ عکس و قیمت همان ترکیب نمایش داده می‌شود.' );
$lav->set_description( 'لاوین برای نشیمن‌هایی طراحی شده که هم راحتی می‌خواهند و هم ظاهر سبک. اسکلت، فوم و رویه‌کوبی در کارگاه آرچن انجام می‌شود و می‌توانید ابعاد را هم به اندازه‌ی فضای خودتان سفارش بدهید.' . "\n\n" . '(متن نمونه؛ با توضیحات واقعی هر محصول جایگزین می‌شود.)' );
$lav->set_attributes( [ $attr( 'pa_fabric', $fab, true ), $attr( 'pa_color', $col, true ), $attr( 'pa_leg', $leg, true ) ] );
$lav->set_default_attributes( [ 'pa_fabric' => 'velvet', 'pa_color' => 'emerald', 'pa_leg' => 'walnut' ] );
$lav->update_meta_data( '_aw_demo', 'lavin' );
$lav->update_meta_data( '_aw_subtitle', 'سه‌نفره · مخمل' );
$lav->set_weight( '' );
$lid = $lav->save();
// dimensions as attribute-like custom meta (shown in "additional info" via description for now)
$existing = [];
foreach ( $lav->get_children() as $vid ) {
	$v = wc_get_product( $vid );
	$a = $v->get_attributes();
	$existing[ ( $a['pa_color'] ?? '' ) . '|' . ( $a['pa_leg'] ?? '' ) ] = $vid;
}
$fdelta = [ 'velvet' => 0, 'linen' => -2000000, 'leather' => 9000000 ];
foreach ( $colors as $c => [ $cn, $f ] ) {
	foreach ( $legs as $l => [ $ln, $bg, $ld ] ) {
		$vid = $existing[ "$c|$l" ] ?? 0;
		$v   = $vid ? wc_get_product( $vid ) : new WC_Product_Variation();
		$v->set_parent_id( $lid );
		$v->set_attributes( [ 'pa_fabric' => $f, 'pa_color' => $c, 'pa_leg' => $l ] );
		$v->set_regular_price( (string) ( 48500000 + $fdelta[ $f ] + $ld ) );
		$v->set_stock_status( 'instock' );
		$v->set_image_id( 'grey' === $c ? 0 : $media( "var/lavin-$c-$l.webp" ) );
		$v->save();
	}
}
WC_Product_Variable::sync( $lid );
$log( "lavin $lid" );

$pids = [ 'lavin' => $lid ];
$pids['soren']  = $simple( 'soren', 'راحتی مدل سورن', 'سه‌نفره · چرم', 'sofa', 'sofa-leather.jpg', 61000000, [ 'cognac', 'cream' ] );
$pids['aramis'] = $simple( 'aramis', 'ال مدل آرامیس', 'ال چپ و راست · کتان', 'l-sofa', 'sofa-l.jpg', 0, [ 'cream', 'grey' ], 'new' );
$pids['rose']   = $simple( 'rose', 'تک‌نفره مدل رز', 'دکمه‌دوزی · مخمل', 'armchair', 'armchair-white.jpg', 19800000, [ 'cream', 'navy', 'emerald' ] );
$pids['nila']   = $simple( 'nila', 'راحتی مدل نیلا', 'دونفره · مخمل', 'sofa', 'sofa-blue.jpg', 39000000, [ 'navy', 'grey', 'mustard' ] );
$pids['ava']    = $simple( 'ava', 'صندلی مدل آوا', 'ناهارخوری · پایه چوبی', 'dining', 'chair-grey.jpg', 0, [ 'grey', 'cream', 'emerald' ] );
$log( 'products ' . implode( ',', $pids ) );

/* ---------- Elementor helpers ---------- */
$eid = fn() => substr( md5( uniqid( '', true ) . wp_rand() ), 0, 7 );
$zero = [ 'unit' => 'px', 'top' => '0', 'right' => '0', 'bottom' => '0', 'left' => '0', 'isLinked' => true ];
$box = function ( array $children, array $set = [], bool $inner = false ) use ( $eid, $zero ) {
	return [ 'id' => $eid(), 'elType' => 'container', 'isInner' => $inner, 'elements' => $children, 'settings' => array_merge( [
		'content_width' => 'full', 'padding' => $zero, 'flex_gap' => [ 'unit' => 'px', 'size' => 0, 'column' => '0', 'row' => '0' ],
	], $set ) ];
};
$w = fn( string $type, array $set = [] ) => [ 'id' => $eid(), 'elType' => 'widget', 'widgetType' => $type, 'settings' => $set, 'elements' => [] ];
$url = fn( string $u, bool $ext = false ) => [ 'url' => $u, 'is_external' => $ext ? 'on' : '', 'nofollow' => '' ];
$save = function ( int $id, array $data, string $type ) {
	update_post_meta( $id, '_elementor_edit_mode', 'builder' );
	update_post_meta( $id, '_elementor_template_type', $type );
	update_post_meta( $id, '_elementor_version', defined( 'ELEMENTOR_VERSION' ) ? ELEMENTOR_VERSION : '' );
	if ( defined( 'ELEMENTOR_PRO_VERSION' ) ) { update_post_meta( $id, '_elementor_pro_version', ELEMENTOR_PRO_VERSION ); }
	update_post_meta( $id, '_elementor_data', wp_slash( wp_json_encode( $data ) ) );
	delete_post_meta( $id, '_elementor_css' );
	delete_post_meta( $id, '_elementor_element_cache' );
};
$post = function ( string $key, string $type, string $title, array $extra = [] ) {
	$ids = get_posts( [ 'post_type' => $type, 'meta_key' => '_aw_build', 'meta_value' => $key, 'numberposts' => 1, 'fields' => 'ids', 'post_status' => 'any' ] );
	$id  = $ids ? $ids[0] : wp_insert_post( array_merge( [ 'post_type' => $type, 'post_title' => $title, 'post_status' => 'publish' ], $extra ) );
	update_post_meta( $id, '_aw_build', $key );
	return (int) $id;
};

$home    = home_url( '/' );
$shop    = function_exists( 'wc_get_page_permalink' ) ? wc_get_page_permalink( 'shop' ) : $home;
$lavUrl  = get_permalink( $lid );
$catUrl  = fn( $slug ) => get_term_link( $cats[ $slug ] );

/* ---------- Home page ---------- */
$hid = $post( 'home', 'page', 'خانه' );
update_post_meta( $hid, '_wp_page_template', 'elementor_header_footer' );
$homeData = [
	$box( [ $w( 'aw-hero', [ 'image' => $m( 'hero-living.jpg' ), 'c1_img' => $m( 'sofa-green.jpg' ), 'c1_link' => $url( $lavUrl ), 'b1_link' => $url( '#custom' ), 'b2_link' => $url( '#collections' ) ] ) ] ),
	$box( [ $w( 'aw-marquee' ) ] ),
	$box( [ $w( 'aw-categories', [ 'btn_link' => $url( $shop ), 'items' => [
		[ '_id' => $eid(), 'title' => 'مبل ال', 'sub' => 'برای پذیرایی‌های بزرگ', 'image' => $m( 'sofa-l.jpg' ), 'link' => $url( $catUrl( 'l-sofa' ) ) ],
		[ '_id' => $eid(), 'title' => 'راحتی', 'sub' => 'دو و سه‌نفره', 'image' => $m( 'sofa-leather.jpg' ), 'link' => $url( $catUrl( 'sofa' ) ) ],
		[ '_id' => $eid(), 'title' => 'تک‌نفره', 'sub' => 'گوشه‌ی دنج خانه', 'image' => $m( 'armchair-yellow.jpg' ), 'link' => $url( $catUrl( 'armchair' ) ) ],
		[ '_id' => $eid(), 'title' => 'ناهارخوری', 'sub' => 'چهار، شش و هشت‌نفره', 'image' => $m( 'dining.jpg' ), 'link' => $url( $catUrl( 'dining' ) ) ],
		[ '_id' => $eid(), 'title' => 'سرویس خواب', 'sub' => 'تاج پارچه‌ای', 'image' => $m( 'bedroom.jpg' ), 'link' => $url( $catUrl( 'bedroom' ) ) ],
	] ] ) ] ),
	$box( [ $w( 'aw-products', [ 'source' => 'ids', 'ids' => implode( ',', $pids ), 'btn_link' => $url( $shop ) ] ) ] ),
	$box( [ $w( 'aw-configurator', [ 'models' => [ (string) $lid ] ] ) ] ),
	$box( [ $w( 'aw-steps' ) ] ),
	$box( [ $w( 'aw-dealer', [ 'image' => $m( 'sofa-grey.jpg' ) ] ) ] ),
	$box( [ $w( 'aw-visit', [ 'image' => $m( 'living-leather.jpg' ) ] ) ] ),
];
$save( $hid, $homeData, 'wp-page' );
update_option( 'show_on_front', 'page' );
update_option( 'page_on_front', $hid );
$log( "home $hid" );

/* ---------- Theme Builder templates ---------- */
$tpl = function ( string $key, string $type, string $title, array $data, array $conditions ) use ( $post, $save ) {
	$id = $post( $key, 'elementor_library', $title );
	wp_set_object_terms( $id, $type, 'elementor_library_type' );
	$save( $id, $data, $type );
	update_post_meta( $id, '_elementor_conditions', $conditions );
	return $id;
};
$links = [
	[ '_id' => $eid(), 'text' => 'خانه', 'link' => $url( $home ) ],
	[ '_id' => $eid(), 'text' => 'فروشگاه', 'link' => $url( $shop ) ],
	[ '_id' => $eid(), 'text' => 'مبل راحتی', 'link' => $url( $catUrl( 'sofa' ) ) ],
	[ '_id' => $eid(), 'text' => 'سفارش اختصاصی', 'link' => $url( $home . '#custom' ) ],
	[ '_id' => $eid(), 'text' => 'همکاری', 'link' => $url( $home . '#dealers' ) ],
	[ '_id' => $eid(), 'text' => 'تماس', 'link' => $url( $home . '#visit' ) ],
];
$hdr = $tpl( 'header', 'header', 'آرچن: هدر', [ $box( [ $w( 'aw-header', [ 'links' => $links, 'staging' => 'نسخه‌ی آزمایشی · عکس‌ها، نام مدل‌ها و قیمت‌ها نمونه‌اند و با اطلاعات شما جایگزین می‌شوند' ] ) ] ) ], [ 'include/general' ] );
$ftr = $tpl( 'footer', 'footer', 'آرچن: فوتر', [ $box( [ $w( 'aw-footer', [
	'c1_links' => array_map( fn( $s, $t ) => [ '_id' => $eid(), 'text' => $t, 'link' => $url( $catUrl( $s ) ) ], array_keys( $cats ), [ 'مبل ال', 'مبل راحتی', 'تک‌نفره', 'ناهارخوری', 'سرویس خواب' ] ),
	'c2_links' => [
		[ '_id' => $eid(), 'text' => 'سفارش اختصاصی', 'link' => $url( $home . '#custom' ) ],
		[ '_id' => $eid(), 'text' => 'روند ساخت', 'link' => $url( $home . '#process' ) ],
		[ '_id' => $eid(), 'text' => 'همکاری با فروشگاه‌ها', 'link' => $url( $home . '#dealers' ) ],
		[ '_id' => $eid(), 'text' => 'تماس و کارگاه', 'link' => $url( $home . '#visit' ) ],
	],
] ), $w( 'aw-whatsapp' ) ] ) ], [ 'include/general' ] );

$boxed = [ 'content_width' => 'boxed', 'boxed_width' => [ 'unit' => 'px', 'size' => 1280 ], 'padding' => [ 'unit' => 'px', 'top' => '20', 'right' => '20', 'bottom' => '20', 'left' => '20', 'isLinked' => false ] ];
$prod = $tpl( 'product', 'product', 'آرچن: صفحه‌ی محصول', [
	$box( [ $w( 'woocommerce-breadcrumb' ) ], array_merge( $boxed, [ 'css_classes' => 'aw-scope' ] ) ),
	$box( [
		$box( [ $w( 'aw-gallery' ) ], [ 'css_classes' => 'aw-gal-sticky', 'width' => [ 'unit' => '%', 'size' => 55 ], 'width_tablet' => [ 'unit' => '%', 'size' => 100 ], 'width_mobile' => [ 'unit' => '%', 'size' => 100 ] ], true ),
		$box( [
			$w( 'woocommerce-product-title', [ 'header_size' => 'h1', '__dynamic__' => [ 'title' => '[elementor-tag id="' . $eid() . '" name="woocommerce-product-title-tag" settings="%7B%7D"]' ] ] ),
			$w( 'woocommerce-product-short-description' ),
			$w( 'woocommerce-product-price' ),
			$w( 'woocommerce-product-add-to-cart' ),
			$w( 'aw-product-extra' ),
		], [ 'css_classes' => 'aw-pinfo aw-scope', 'flex_direction' => 'column', 'width' => [ 'unit' => '%', 'size' => 40 ], 'width_tablet' => [ 'unit' => '%', 'size' => 100 ], 'width_mobile' => [ 'unit' => '%', 'size' => 100 ], 'flex_gap' => [ 'unit' => 'px', 'size' => 10, 'column' => '10', 'row' => '10' ] ], true ),
	], array_merge( $boxed, [ 'flex_direction' => 'row', 'flex_direction_tablet' => 'column', 'flex_direction_mobile' => 'column', 'flex_wrap' => 'nowrap', 'justify_content' => 'space-between', 'flex_gap' => [ 'unit' => 'px', 'size' => 48, 'column' => '48', 'row' => '24' ] ] ) ),
	$box( [ $w( 'woocommerce-product-data-tabs' ) ], array_merge( $boxed, [ 'css_classes' => 'aw-scope' ] ) ),
	$box( [ $w( 'aw-products', [ 'source' => 'related', 'limit' => 4, 'cols' => '4', 'tag' => 'محصولات مرتبط', 'title' => 'شاید این‌ها را هم <em>بپسندید</em>', 'sub' => '', 'btn_text' => '', 'anchor' => '' ] ), $w( 'aw-sticky-cart' ) ] ),
], [ 'include/product' ] );
$log( "templates $hdr $ftr $prod" );

if ( class_exists( '\ElementorPro\Modules\ThemeBuilder\Module' ) ) {
	\ElementorPro\Modules\ThemeBuilder\Module::instance()->get_conditions_manager()->get_cache()->regenerate();
	$log( 'conditions regenerated' );
}

/* ---------- site options ---------- */
update_option( 'elementor_google_font', '0' );
update_option( 'elementor_font_display', 'swap' );
update_option( 'elementor_disable_color_schemes', 'yes' );
update_option( 'elementor_disable_typography_schemes', 'yes' );
update_option( 'woocommerce_coming_soon', 'no' );
update_option( 'woocommerce_enable_reviews', 'no' );
update_option( 'blog_public', '0' );
if ( class_exists( '\Elementor\Plugin' ) ) { \Elementor\Plugin::$instance->files_manager->clear_cache(); }
flush_rewrite_rules( false );
$log( 'done ' . $home );
