<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;
use Elementor\Controls_Manager as CM;

class AW_Footer extends AW_Base {
	public function get_name() { return 'aw-footer'; }
	public function get_title() { return 'آرچن: فوتر'; }
	public function get_icon() { return 'eicon-footer'; }
	private function links_rep( string $id, string $label, array $def ) {
		$r = new Repeater();
		$r->add_control( 'text', [ 'label' => 'متن', 'type' => CM::TEXT, 'default' => '' ] );
		$r->add_control( 'link', [ 'label' => 'لینک', 'type' => CM::URL, 'default' => [ 'url' => '' ] ] );
		$r->add_control( 'ltr', [ 'label' => 'چپ‌به‌راست', 'type' => CM::SWITCHER, 'return_value' => 'yes' ] );
		$this->rep( $id, $label, $r, $def, '{{{ text }}}' );
	}
	protected function register_controls() {
		$this->sec();
		$this->txt( 'brand', 'نام برند', 'مبل آرچن' );
		$this->txt( 'letter', 'حرف نشان', 'آ' );
		$this->txt( 'logo', 'لوگو (اختیاری)', [ 'url' => '' ], 'media' );
		$this->txt( 'about', 'متن معرفی', 'تولیدی مبلمان و دکوراسیون. ساخت در کارگاه خودمان در کوهسار، فروش تکی و عمده.', 'area' );
		$this->txt( 'trust', 'کد نمادها (اینماد و …)', '<span>جای نماد اعتماد</span><span>جای مجوز</span>', 'area', [ 'description' => 'کد HTML نماد اعتماد الکترونیکی را اینجا بگذارید.' ] );
		$this->end_controls_section();
		$this->sec( 'ستون‌ها', 'sec_cols' );
		$this->txt( 'c1', 'ستون ۱: عنوان', 'فروشگاه' );
		$this->links_rep( 'c1_links', 'ستون ۱: لینک‌ها', [
			[ 'text' => 'مبل ال', 'link' => [ 'url' => '/shop/' ] ], [ 'text' => 'مبل راحتی', 'link' => [ 'url' => '/shop/' ] ], [ 'text' => 'تک‌نفره', 'link' => [ 'url' => '/shop/' ] ], [ 'text' => 'ناهارخوری', 'link' => [ 'url' => '/shop/' ] ], [ 'text' => 'سرویس خواب', 'link' => [ 'url' => '/shop/' ] ],
		] );
		$this->txt( 'c2', 'ستون ۲: عنوان', 'آرچن' );
		$this->links_rep( 'c2_links', 'ستون ۲: لینک‌ها', [
			[ 'text' => 'سفارش اختصاصی', 'link' => [ 'url' => '/#custom' ] ], [ 'text' => 'روند ساخت', 'link' => [ 'url' => '/#process' ] ], [ 'text' => 'همکاری با فروشگاه‌ها', 'link' => [ 'url' => '/#dealers' ] ], [ 'text' => 'تماس و کارگاه', 'link' => [ 'url' => '/#visit' ] ],
		] );
		$this->txt( 'c3', 'ستون ۳: عنوان', 'تماس' );
		$this->links_rep( 'c3_links', 'ستون ۳: موارد', [
			[ 'text' => '۰۹۱۲ ۸۶۳ ۶۷۲۵', 'link' => [ 'url' => 'tel:+989128636725' ], 'ltr' => 'yes' ],
			[ 'text' => '۰۲۶ ۴۴۶۹ ۰۱۲۳', 'link' => [ 'url' => 'tel:+982644690123' ], 'ltr' => 'yes' ],
			[ 'text' => 'هر روز ۹ تا ۲۰' ],
			[ 'text' => 'archencompany.official', 'link' => [ 'url' => 'https://instagram.com/archencompany.official', 'is_external' => 'on' ], 'ltr' => 'yes' ],
		] );
		$this->txt( 'bottom_r', 'نوشته‌ی پایین (راست)', '© مبل آرچن · تولیدی مبلمان و دکوراسیون' );
		$this->txt( 'bottom_l', 'نوشته‌ی پایین (چپ)', 'طراحی و ساخت: گروه فنی مهندسی همبروب · hamberweb.com' );
		$this->end_controls_section();
	}
	private function col( string $title, array $links ): string {
		$o = '<div><h5>' . esc_html( $title ) . '</h5><ul>';
		foreach ( $links as $l ) {
			$t = '<span' . ( 'yes' === ( $l['ltr'] ?? '' ) ? ' dir="ltr"' : '' ) . '>' . esc_html( $l['text'] ) . '</span>';
			$o .= '<li>' . ( ! empty( $l['link']['url'] ) ? '<a ' . aw_link_attrs( $l['link'] ) . '>' . $t . '</a>' : $t ) . '</li>';
		}
		return $o . '</ul></div>';
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		$brand = ! empty( $s['logo']['url'] ) ? aw_img( $s['logo'], $s['brand'], 'style="height:64px;width:auto"' ) : '<i>' . esc_html( $s['letter'] ) . '</i>' . esc_html( $s['brand'] );
		echo '<div class="aw"><footer><div class="in"><div class="fgrid"><div><a class="brand" href="' . esc_url( home_url( '/' ) ) . '">' . $brand . '</a><p style="margin:0">' . esc_html( $s['about'] ) . '</p>'; // phpcs:ignore
		if ( $s['trust'] ) { echo '<div class="trust">' . wp_kses_post( $s['trust'] ) . '</div>'; }
		echo '</div>' . $this->col( $s['c1'], (array) $s['c1_links'] ) . $this->col( $s['c2'], (array) $s['c2_links'] ) . $this->col( $s['c3'], (array) $s['c3_links'] ); // phpcs:ignore
		echo '</div><div class="fbot"><span>' . esc_html( $s['bottom_r'] ) . '</span><span>' . esc_html( $s['bottom_l'] ) . '</span></div></div></footer></div>';
	}
}
