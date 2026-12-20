%% load

lp_filepath = '.\lp_depth\';
lp_fitpath = '.\lp_fit_files\';
lp_filename = {'1105*10mm*'};
% for d = 0:15:165
%     lp_filename = [lp_filename,{sprintf('1024*_%dd*',d)}];
% end

figure
labels = {};
colorList = parula(6);
% colorList = repmat(colorList(1:6,:),4,1);
idx = 1;
for i=1:length(lp_filename)
    lp_file = dir(fullfile(lp_filepath,lp_filename{i}));
    for j=1:length(lp_file)
        load(fullfile(lp_filepath,lp_file(j).name));
        load(fullfile(lp_fitpath,lp_file(j).name));
    
        mtf_fit = lp_model.mtf_fit;
        f_max = lp_model.f_max;
    
        f2 = linspace(1e-3,f_max,50);
        a2 = mtf_fit(f2);
        
        % 使用第i种颜色，确保点线使用相同颜色
        color = colorList(idx, :); idx = idx+1;
        hold on
        
        plot(f2,a2,'-','Color', color, 'LineWidth',1)
        labels = [labels,lp_file(j).name];
    
        % plot(f2,a2,'-','Color', color)
        % plot(f0,mod,'.-', 'Color', color)
        % labels = [labels,lp_file(1).name,{''}];
        % 
        
        % plot(f0,mod,'.-', 'Color', color)
        % labels = [labels,lp_file(j).name];
    end
end
legend(labels,'Interpreter','none','Location','best')
grid on
grid minor