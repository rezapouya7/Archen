<?php
defined( 'ABSPATH' ) || exit;
use Elementor\Repeater;
use Elementor\Controls_Manager as CM;

class AW_Marquee extends AW_Base {
	public function get_name() { return 'aw-marquee'; }
	public function get_title() { return 'آرچن: نوار متحرک'; }
	public function get_icon() { return 'eicon-animation-text'; }

	protected function register_controls() {
		$this->sec();
		$r = new Repeater();
		$r->add_control( 'text', [ 'label' => 'متن', 'type' => CM::TEXT, 'default' => '' ] );
		$this->rep( 'words', 'عبارت‌ها', $r, array_map( fn( $t ) => [ 'text' => $t ], [ 'ساخت در کارگاه خودمان', 'مخمل، کتان و چرم', 'پایه‌ی چوبی و فلزی', 'قیمت مستقیم تولیدی', 'ابعاد سفارشی', 'فروش تکی و عمده', 'ارسال به سراسر کشور' ] ), '{{{ text }}}' );
		$this->add_control( 'speed', [ 'label' => 'مدت یک دور (ثانیه)', 'type' => CM::NUMBER, 'default' => 32, 'min' => 5, 'max' => 120 ] );
		$this->end_controls_section();
	}
	protected function render() {
		$s = $this->get_settings_for_display();
		$w = '';
		foreach ( (array) $s['words'] as $x ) { $w .= '<span>' . esc_html( $x['text'] ) . '</span>'; }
		printf( '<div class="aw"><div class="marquee" aria-hidden="true"><div class="track" style="animation-duration:%ds">%s%s</div></div></div>', (int) $s['speed'], $w, $w ); // phpcs:ignore
	}
}
