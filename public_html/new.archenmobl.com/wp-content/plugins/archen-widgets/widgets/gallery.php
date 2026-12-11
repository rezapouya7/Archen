<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Controls_Manager as CM;

class AW_Gallery extends AW_Base {
	public function get_name() { return 'aw-gallery'; }
	public function get_title() { return 'آرچن: گالری ترکیب‌ها'; }
	public function get_icon() { return 'eicon-product-images'; }
	protected function register_controls() {
		$this->sec();
		$this->txt( 'v1', 'نمای ۱', 'نمای کامل' );
		$this->txt( 'v2', 'نمای ۲ (نزدیک پارچه)', 'پارچه' );
		$this->add_control( 'v2_z', [ 'label' => 'بزرگ‌نمایی نمای ۲', 'type' => CM::NUMBER, 'default' => 3.2, 'step' => 0.1 ] );
		$this->txt( 'v2_x', 'مرکز افقی نمای ۲ (٪)', '36' );
		$this->txt( 'v2_y', 'مرکز عمودی نمای ۲ (٪)', '50' );
		$this->txt( 'v3', 'نمای ۳ (نزدیک پایه)', 'پایه' );
		$this->add_control( 'v3_z', [ 'label' => 'بزرگ‌نمایی نمای ۳', 'type' => CM::NUMBER, 'default' => 4, 'step' => 0.1 ] );
		$this->txt( 'v3_x', 'مرکز افقی نمای ۳ (٪)', '82' );
		$this->txt( 'v3_y', 'مرکز عمودی نمای ۳ (٪)', '80' );
		$this->txt( 'nophoto', 'پیام نبودِ عکس ترکیب', 'عکس این ترکیب هنوز آماده نیست؛ عکس پایه‌ی مدل و نمونه‌ی پارچه نمایش داده می‌شود.', 'area' );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		$p = aw_current_product();
		if ( ! $p ) { echo '<div class="aw"><p class="sub">محصولی برای پیش‌نمایش نیست.</p></div>'; return; }
		$base   = wp_get_attachment_image_url( $p->get_image_id(), 'large' ) ?: wc_placeholder_img_src( 'large' );
		$views  = [
			[ 'n' => $s['v1'], 'z' => 1, 'x' => '50%', 'y' => '50%' ],
			[ 'n' => $s['v2'], 'z' => (float) $s['v2_z'], 'x' => (float) $s['v2_x'] . '%', 'y' => (float) $s['v2_y'] . '%' ],
			[ 'n' => $s['v3'], 'z' => (float) $s['v3_z'], 'x' => (float) $s['v3_x'] . '%', 'y' => (float) $s['v3_y'] . '%' ],
		];
		$views = array_values( array_filter( $views, fn( $v ) => '' !== $v['n'] ) );
		$gids  = $p->get_gallery_image_ids();
		if ( $gids ) {
			$views = [ [ 'n' => '', 'z' => 1, 'x' => '50%', 'y' => '50%' ] ];
			foreach ( $gids as $gid ) {
				$u = wp_get_attachment_image_url( $gid, 'large' );
				if ( $u ) { $views[] = [ 'n' => '', 'z' => 1, 'x' => '50%', 'y' => '50%', 'src' => $u ]; }
			}
		}
		printf(
			'<div class="aw aw-gal" data-base="%s" data-base-id="%d" data-views="%s" data-nophoto="%s"><div class="gal"><div class="gmain"><div class="stage"><img src="%s" alt="%s"></div><div class="nophoto" hidden></div><div class="fabchip" hidden><i></i><span></span></div></div><div class="thumbs"></div></div></div>',
			esc_url( $base ), (int) $p->get_image_id(), esc_attr( wp_json_encode( $views ) ), esc_attr( $s['nophoto'] ), esc_url( $base ), esc_attr( $p->get_name() )
		);
	}
}
