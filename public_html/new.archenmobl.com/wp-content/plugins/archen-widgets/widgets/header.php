<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;

class AW_Header extends AW_Base {
	public function get_name() { return 'aw-header'; }
	public function get_title() { return 'آرچن: هدر'; }
	public function get_icon() { return 'eicon-header'; }

	protected function register_controls() {
		$this->sec();
		$this->txt( 'staging', 'نوار اطلاعیه‌ی بالا (خالی = نمایش نده)', '', 'area' );
		$this->txt( 'brand', 'نام برند', 'مبل آرچن' );
		$this->txt( 'letter', 'حرف نشان (وقتی لوگو نیست)', 'آ' );
		$this->txt( 'logo', 'لوگو (اختیاری)', [ 'url' => '' ], 'media' );
		$r = new Repeater();
		$r->add_control( 'text', [ 'label' => 'متن', 'type' => \Elementor\Controls_Manager::TEXT, 'default' => 'لینک' ] );
		$r->add_control( 'link', [ 'label' => 'لینک', 'type' => \Elementor\Controls_Manager::URL, 'default' => [ 'url' => '/' ] ] );
		$this->rep( 'links', 'منو', $r, [
			[ 'text' => 'خانه', 'link' => [ 'url' => '/' ] ],
			[ 'text' => 'فروشگاه', 'link' => [ 'url' => '/shop/' ] ],
			[ 'text' => 'سفارش اختصاصی', 'link' => [ 'url' => '/#custom' ] ],
			[ 'text' => 'روند ساخت', 'link' => [ 'url' => '/#process' ] ],
			[ 'text' => 'همکاری', 'link' => [ 'url' => '/#dealers' ] ],
			[ 'text' => 'تماس', 'link' => [ 'url' => '/#visit' ] ],
		], '{{{ text }}}' );
		$this->txt( 'search', 'آیکون جستجو', 'yes', 'switch' );
		$this->txt( 'cart', 'آیکون سبد خرید', 'yes', 'switch' );
		$this->txt( 'cta', 'متن دکمه', 'مشاوره‌ی رایگان' );
		$this->txt( 'cta_msg', 'پیام واتساپ دکمه', 'سلام، برای خرید مبل مشاوره می‌خواستم.', 'area' );
		$this->txt( 'drawer_cta', 'متن دکمه در منوی موبایل', 'مشاوره در واتساپ' );
		$this->end_controls_section();
	}

	protected function render() {
		$s    = $this->get_settings_for_display();
		$path = trailingslashit( (string) wp_parse_url( $_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH ) ); // phpcs:ignore
		$links = '';
		foreach ( (array) $s['links'] as $l ) {
			$u   = (string) ( $l['link']['url'] ?? '' );
			$p   = trailingslashit( (string) wp_parse_url( $u, PHP_URL_PATH ) );
			$cur = $u && ! str_contains( $u, '#' ) && $p === $path ? ' class="cur"' : '';
			$links .= '<a ' . aw_link_attrs( $l['link'] ) . $cur . '>' . esc_html( $l['text'] ) . '</a>';
		}
		$cnt = ( function_exists( 'WC' ) && WC()->cart ) ? WC()->cart->get_cart_contents_count() : 0;
		$brand = ! empty( $s['logo']['url'] ) ? aw_img( $s['logo'], $s['brand'], 'style="height:58px;width:auto"' ) : '<i>' . esc_html( $s['letter'] ) . '</i>' . esc_html( $s['brand'] );
		echo '<div class="aw aw-header">';
		if ( false && ! empty( $s['staging'] ) ) { echo '<div class="staging">' . esc_html( $s['staging'] ) . '</div>'; }
		echo '<header class="top"><div class="in">';
		echo '<a class="brand" href="' . esc_url( home_url( '/' ) ) . '">' . $brand . '</a>'; // phpcs:ignore
		echo '<nav class="menu" aria-label="منوی اصلی">' . $links . '</nav><div class="hact">'; // phpcs:ignore
		if ( 'yes' === $s['search'] ) {
			echo '<button class="ib aw-search-t" type="button" aria-label="جستجو" aria-expanded="false"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg></button>';
		}
		if ( 'yes' === $s['cart'] && function_exists( 'wc_get_cart_url' ) ) {
			echo '<a class="ib" href="' . esc_url( wc_get_cart_url() ) . '" aria-label="سبد خرید"><svg viewBox="0 0 24 24"><path d="M3 4h2l2.4 11.2a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 8H6.2"/><circle cx="10" cy="20.5" r="1.2"/><circle cx="17" cy="20.5" r="1.2"/></svg><span class="cnt num aw-cnt">' . ( $cnt ? esc_html( number_format_i18n( $cnt ) ) : '' ) . '</span></a>';
		}
		if ( $s['cta'] ) {
			echo '<a class="btn sm" href="' . esc_url( aw_wa( $s['cta_msg'] ) ) . '" target="_blank" rel="noopener">' . esc_html( $s['cta'] ) . '</a>';
		}
		echo '<button class="ib burger" type="button" aria-label="منو" aria-expanded="false"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h10"/></svg></button>';
		echo '</div></div>';
		if ( 'yes' === $s['search'] ) {
			echo '<div class="search-pop" hidden><div class="in"><form role="search" action="' . esc_url( home_url( '/' ) ) . '"><input type="search" name="s" placeholder="جستجوی مبل، مدل یا پارچه…" aria-label="جستجو"><input type="hidden" name="post_type" value="product"><button class="btn sm" type="submit">جستجو</button></form></div></div>';
		}
		echo '</header><div class="drawer"><nav aria-label="منوی موبایل">' . $links; // phpcs:ignore
		if ( $s['drawer_cta'] ) {
			echo '<a class="btn" href="' . esc_url( aw_wa( $s['cta_msg'] ) ) . '" target="_blank" rel="noopener">' . esc_html( $s['drawer_cta'] ) . '</a>';
		}
		echo '</nav></div></div>';
	}
}
