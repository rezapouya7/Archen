<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Controls_Manager as CM;

class AW_Products extends AW_Base {
	public function get_name() { return 'aw-products'; }
	public function get_title() { return 'آرچن: محصولات'; }
	public function get_icon() { return 'eicon-products'; }

	protected function register_controls() {
		$this->sec();
		$this->head_controls( 'products', 'محصولات منتخب', 'ساخته‌شده برای <em>سال‌ها</em> استفاده', 'روی هر محصول بزنید تا پارچه، رنگ و پایه را انتخاب کنید و قیمت همان ترکیب را ببینید.', true, 'مشاهده‌ی فروشگاه', '/shop/' );
		$this->add_control( 'source', [ 'label' => 'محصولات', 'type' => CM::SELECT, 'default' => 'recent', 'options' => [
			'recent' => 'جدیدترین', 'featured' => 'ویژه (ستاره‌دار)', 'ids' => 'انتخاب دستی', 'cat' => 'از یک دسته', 'related' => 'مرتبط (صفحه‌ی محصول)', 'query' => 'کوئری فعلی (آرشیو فروشگاه)',
		] ] );
		$this->add_control( 'ids', [ 'label' => 'شناسه‌ی محصولات (با کاما)', 'type' => CM::TEXT, 'default' => '', 'condition' => [ 'source' => 'ids' ] ] );
		$cats = [];
		foreach ( (array) get_terms( [ 'taxonomy' => 'product_cat', 'hide_empty' => false ] ) as $t ) {
			if ( $t instanceof WP_Term ) { $cats[ $t->slug ] = $t->name; }
		}
		$this->add_control( 'cat', [ 'label' => 'دسته', 'type' => CM::SELECT, 'options' => $cats, 'default' => '', 'condition' => [ 'source' => 'cat' ] ] );
		$this->add_control( 'limit', [ 'label' => 'تعداد', 'type' => CM::NUMBER, 'default' => 6, 'min' => 1, 'max' => 48 ] );
		$this->add_control( 'cols', [ 'label' => 'ستون‌ها (دسکتاپ)', 'type' => CM::SELECT, 'default' => '3', 'options' => [ '3' => '۳', '4' => '۴' ] ] );
		$this->add_control( 'soft', [ 'label' => 'پس‌زمینه‌ی رنگی', 'type' => CM::SWITCHER, 'default' => 'yes', 'return_value' => 'yes' ] );
		$this->txt( 'call', 'متن محصول بدون قیمت', 'تماس بگیرید' );
		$this->end_controls_section();
	}

	private function query( array $s ): array {
		if ( ! function_exists( 'wc_get_products' ) ) { return []; }
		$n = max( 1, (int) $s['limit'] );
		switch ( $s['source'] ) {
			case 'ids':
				$ids = array_filter( array_map( 'absint', explode( ',', (string) $s['ids'] ) ) );
				return $ids ? wc_get_products( [ 'include' => $ids, 'orderby' => 'include', 'limit' => $n, 'status' => 'publish' ] ) : [];
			case 'cat':
				return wc_get_products( [ 'category' => [ $s['cat'] ], 'limit' => $n, 'status' => 'publish' ] );
			case 'featured':
				return wc_get_products( [ 'featured' => true, 'limit' => $n, 'status' => 'publish' ] );
			case 'related':
				$pid = get_the_ID();
				$ids = $pid ? wc_get_related_products( $pid, $n ) : [];
				return $ids ? wc_get_products( [ 'include' => $ids, 'limit' => $n ] ) : wc_get_products( [ 'limit' => $n, 'exclude' => [ $pid ], 'status' => 'publish' ] );
			case 'query':
				global $wp_query;
				return array_filter( array_map( 'wc_get_product', wp_list_pluck( (array) $wp_query->posts, 'ID' ) ) );
			default:
				return wc_get_products( [ 'limit' => $n, 'orderby' => 'date', 'order' => 'DESC', 'status' => 'publish' ] );
		}
	}

	public static function card( WC_Product $p, int $i, string $call ): string {
		$img   = wp_get_attachment_image_url( $p->get_image_id(), 'medium_large' ) ?: wc_placeholder_img_src( 'medium_large' );
		$tags  = wc_get_product_terms( $p->get_id(), 'product_tag', [ 'fields' => 'all' ] );
		$badge = '';
		if ( $tags ) {
			$new   = str_contains( $tags[0]->slug, 'new' ) || str_contains( $tags[0]->name, 'جدید' );
			$badge = '<span class="badge' . ( $new ? ' new' : '' ) . '">' . esc_html( $tags[0]->name ) . '</span>';
		}
		$sub = (string) $p->get_meta( '_aw_subtitle' );
		if ( '' === $sub ) {
			$sub = implode( ' · ', wp_list_pluck( wc_get_product_terms( $p->get_id(), 'product_cat', [ 'fields' => 'all' ] ), 'name' ) );
		}
		$dots = '';
		if ( taxonomy_exists( 'pa_color' ) ) {
			foreach ( array_slice( wc_get_product_terms( $p->get_id(), 'pa_color', [ 'fields' => 'all' ] ), 0, 4 ) as $t ) {
				$dots .= '<i style="background:' . aw_term_bg( $t->term_id ) . '" title="' . esc_attr( $t->name ) . '"></i>';
			}
		}
		if ( '' === (string) $p->get_price() ) {
			$price = '<span class="price call">' . esc_html( $call ) . '</span>';
		} elseif ( $p->is_type( 'variable' ) ) {
			$price = '<span class="price num"><small>از </small>' . wc_price( $p->get_variation_price( 'min', true ) ) . '</span>';
		} else {
			$price = '<span class="price num">' . wc_price( wc_get_price_to_display( $p ) ) . '</span>';
		}
		return sprintf(
			'<a class="prod rv" style="transition-delay:%dms" href="%s"><div class="ph">%s<img alt="%s" loading="lazy" src="%s"></div><div class="meta"><div><h3>%s</h3><p>%s</p></div><span class="ask" aria-hidden="true">←</span></div><div class="foot"><div class="dots">%s</div>%s</div></a>',
			( $i % 3 ) * 90, esc_url( $p->get_permalink() ), $badge, esc_attr( $p->get_name() ), esc_url( $img ), esc_html( $p->get_name() ), esc_html( $sub ), $dots, $price
		);
	}

	protected function render() {
		$s     = $this->get_settings_for_display();
		$items = $this->query( $s );
		echo '<div class="aw"><section class="' . ( 'yes' === $s['soft'] ? 'prods' : '' ) . '"' . $this->anchor( $s ) . '><div class="in">'; // phpcs:ignore
		$this->head( $s );
		echo '<div class="pgrid' . ( '4' === $s['cols'] ? ' four' : '' ) . '">';
		foreach ( array_values( $items ) as $i => $p ) {
			echo self::card( $p, $i, (string) $s['call'] ); // phpcs:ignore
		}
		echo '</div></div></section></div>';
	}
}
