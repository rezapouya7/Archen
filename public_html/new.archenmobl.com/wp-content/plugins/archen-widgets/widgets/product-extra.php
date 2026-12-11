<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;
use Elementor\Controls_Manager as CM;

class AW_Product_Extra extends AW_Base {
	public function get_name() { return 'aw-product-extra'; }
	public function get_title() { return 'آرچن: واتساپ و مزیت‌های محصول'; }
	public function get_icon() { return 'eicon-info-box'; }
	protected function register_controls() {
		$this->sec();
		$this->txt( 'wa', 'دکمه‌ی واتساپ', 'استعلام در واتساپ' );
		$this->txt( 'wa_msg', 'شروع پیام', 'سلام، این محصول رو با این ترکیب می‌خواستم:', 'area' );
		$r = new Repeater();
		$r->add_control( 'title', [ 'label' => 'عنوان', 'type' => CM::TEXT, 'default' => '' ] );
		$r->add_control( 'text', [ 'label' => 'توضیح', 'type' => CM::TEXT, 'default' => '' ] );
		$this->rep( 'perks', 'مزیت‌ها', $r, [
			[ 'title' => 'ساخت در کارگاه آرچن', 'text' => 'مستقیم از تولیدی، بدون واسطه' ],
			[ 'title' => 'ارسال به سراسر کشور', 'text' => 'هماهنگی زمان تحویل درب منزل' ],
			[ 'title' => 'بازدید حضوری', 'text' => 'هر روز ۹ تا ۲۰ در کوهسار' ],
		], '{{{ title }}}' );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		$p = aw_current_product();
		$name = $p ? $p->get_name() : '';
		echo '<div class="aw">';
		if ( $s['wa'] ) {
			echo '<div class="pwa"><a class="btn wa aw-pwa" target="_blank" rel="noopener" data-msg="' . esc_attr( $s['wa_msg'] ) . '" data-name="' . esc_attr( $name ) . '" href="' . esc_url( aw_wa( $s['wa_msg'] . "\n" . $name ) ) . '">' . esc_html( $s['wa'] ) . '</a></div>';
		}
		if ( ! empty( $s['perks'] ) ) {
			echo '<div class="perks">';
			foreach ( $s['perks'] as $k ) { echo '<div><i></i><b>' . esc_html( $k['title'] ) . '</b>' . esc_html( $k['text'] ) . '</div>'; }
			echo '</div>';
		}
		echo '</div>';
	}
}
