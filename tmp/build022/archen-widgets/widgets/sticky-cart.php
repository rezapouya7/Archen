<?php
defined( 'ABSPATH' ) || exit;

class AW_Sticky_Cart extends AW_Base {
	public function get_name() { return 'aw-sticky-cart'; }
	public function get_title() { return 'آرچن: نوار خرید موبایل'; }
	public function get_icon() { return 'eicon-cart'; }
	protected function register_controls() {
		$this->sec();
		$this->txt( 'btn', 'متن دکمه', 'افزودن به سبد' );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		$p = aw_current_product();
		if ( ! $p ) { return; }
		echo '<div class="aw"><div class="mbar aw-mbar"><div><small>' . esc_html( $p->get_name() ) . ' <span class="aw-msel"></span></small><b class="num aw-mprice">' . wp_kses_post( $p->get_price_html() ) . '</b></div><button class="btn sm" type="button">' . esc_html( $s['btn'] ) . '</button></div></div>';
	}
}
